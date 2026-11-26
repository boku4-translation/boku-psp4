"""`boku4 extract`: the map text table, and reinsertion into map members.

work/text/ja.tsv (game text: never committed) has one row per map text:
  id      map:event:pair, e.g. A01000:001:00 (stable: the event's slot index and pair index)
  hash    content hash of the body words (identical lines share it: dedup)
  voice   ASCII voice-clip ID stored before the text, "" if none
  text    the body in textcodec notation
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from boku4 import config, ebtext, events, font, systext
from boku4.containers import GzipMember, Ofs3, build_gzip, parse_gzip
from boku4.textcodec import Codec

HEADER = "id\thash\tvoice\ttext"


def codec() -> Codec:
    return Codec(font.load_table())


SYS_EVENTS = "SYS14"                    # pseudo map name: system/sysdata.bin[14], one event per child
SYSDATA = "system/sysdata.bin"
SYS_CHILD = 14


def sys_events(sysdata: bytes) -> list[events.Event]:
    """The system events (research/surfaces.md): sysdata.bin[14] is an OFS3 with one event per child."""
    inner = Ofs3(Ofs3(sysdata).child(SYS_CHILD))
    return [events.parse_event(i, 0, 0, inner.child(i)) for i in range(len(inner.entries))
            if inner.entries[i].size]


def all_texts(disc: Path | None = None) -> Iterator[events.MapText]:
    """Every event text: map dialogue, then the system events (map name SYS14)."""
    yield from events.map_texts(disc)
    sysdata = ((disc or config.DISC) / "cdimg" / SYSDATA).read_bytes()
    for ev in sys_events(sysdata):
        for t in ev.texts:
            yield events.MapText(SYS_EVENTS, ev, t)


def patch_sysdata(sysdata: bytes, reps: dict[tuple[int, int], list[int]]) -> bytes:
    """sysdata.bin with system-event text bodies replaced ({(child, pair): words})."""
    outer = Ofs3(sysdata)
    inner = Ofs3(outer.child(SYS_CHILD))
    per: dict[int, dict[int, list[int]]] = {}
    for (ei, pair), w in reps.items():
        per.setdefault(ei, {})[pair] = w
    new = {ei: events.rewrite_event(events.parse_event(ei, 0, 0, inner.child(ei)), r) for ei, r in per.items()}
    return outer.rewrite({SYS_CHILD: inner.rewrite(new)})


def write_tsv(out: Path, disc: Path | None = None, log=print) -> int:
    c = codec()
    rows = [HEADER]
    hashes: Counter[str] = Counter()
    maps = set()
    sys_hashes: Counter[str] = Counter()
    choice_rows = ["id\tpreset\tflag"]
    for mt in all_texts(disc):
        hashes[mt.text.digest] += 1
        maps.add(mt.map)
        rows.append(f"{mt.id}\t{mt.text.digest}\t{mt.text.voice}\t{c.decode(mt.text.words)}")
        ch = events.choices(mt.event).get(mt.text.pair)
        if ch:
            choice_rows.append(f"{mt.id}\t{ch[0]}\t{ch[1]}")
    n_map = len(rows) - 1
    for tid, words in systext.all_texts(disc):      # after the map and SYS14 rows; salted hash (own groups)
        h = systext.digest(words)
        sys_hashes[h] += 1
        rows.append(f"{tid}\t{h}\t\t{c.decode(words)}")
    if ebtext.image_path().is_file():       # the EBOOT's own strings (boku4.ebtext), in their own groups
        for tid, h, notation in ebtext.japanese(c):
            sys_hashes[h] += 1
            rows.append(f"{tid}\t{h}\t\t{notation}")
    else:
        log(f"extract: {ebtext.image_path()} missing: no EBOOT text rows (run `boku4 build --eboot` first)")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    choices_path(out).write_text("\n".join(choice_rows) + "\n", encoding="utf-8", newline="\n")
    log(f"extract: {n_map} texts from {len(maps)} maps, {len(hashes)} unique -> {out}")
    log(f"extract: {len(rows) - 1 - n_map} system texts in {len(systext.SURFACES)} surfaces, "
        f"{len(sys_hashes)} unique")
    return len(rows) - 1


def choices_path(ja_tsv: Path) -> Path:
    """Texts shown as choice lists (op 0x24, research/event-bytecode.md): id, preset, flag."""
    return ja_tsv.with_name("choices.tsv")


def read_tsv(path: Path) -> dict[str, str]:
    """{text id: text} from a table with at least the id and text columns."""
    lines = path.read_text(encoding="utf-8").splitlines()
    cols = lines[0].split("\t")
    i_id, i_text = cols.index("id"), cols.index("text")
    out = {}
    for line in lines[1:]:
        if line and not line.startswith("#"):
            f = line.split("\t")
            out[f[i_id]] = f[i_text]
    return out


def map_replacements(texts: dict[str, str], c: Codec | None = None) -> dict[str, dict[tuple[int, int], list[int]]]:
    """{map name: {(event, pair): words}} from {text id: text}."""
    c = c or codec()
    out: dict[str, dict[tuple[int, int], list[int]]] = {}
    for tid, s in texts.items():
        if systext.is_sys(tid):
            continue                      # system text: boku4.systext
        m, e, p = events.parse_id(tid)
        out.setdefault(m, {})[(e, p)] = c.encode(s)
    return out


def pad_quiz_buffers(reps: dict[str, dict[tuple[int, int], list[int]]], cap: int,
                     disc: Path | None = None) -> int:
    """Grow every AQ quiz buffer text (events.quiz_buffers) to at least `cap` words, in place in `reps`
    (its built words, else the original), with full-width spaces that the quiz overwrites before
    anything shows them. Returns the number of texts padded."""
    n = 0
    for p in events.map_files(disc):
        _, slot = events.load_slot(p)
        if slot is None:
            continue
        name = events.map_name(p)
        for ev in events.parse_slot(slot):
            for pair in events.quiz_buffers(ev):
                words = reps.get(name, {}).get((ev.index, pair))
                if words is None:
                    words = next(t.words for t in ev.texts if t.pair == pair)
                if len(words) < cap:
                    reps.setdefault(name, {})[(ev.index, pair)] = list(words) + [0] * (cap - len(words))
                    n += 1
    return n


def patch_member(member: bytes, reps: dict[tuple[int, int], list[int]], level: int = 9) -> bytes:
    """A map_gz member (gzip > OFS3) with its slot-1 texts replaced. Unchanged -> same bytes."""
    gz = parse_gzip(member)
    o = events.Ofs3(gz.data)
    slot = o.child(events.SLOT)
    new = events.rewrite_slot(slot, reps)
    if new == slot:
        return member
    return build_gzip(GzipMember(gz.name, gz.mtime, gz.xfl, gz.os, o.rewrite({events.SLOT: new})), level)


def check(tsv: Path, disc: Path | None = None, stress: bool = True, log=print) -> bool:
    """Gate: every text through TSV -> encode -> splice gives the original slot, in every map.

    With `stress`, also grow every text in a map by a random 1-40 words, check the
    re-parsed slot (new bodies; code, voice IDs and terminators unchanged), then
    shrink back and require the same parse as the original. (Not the same bytes:
    growth leaves zero padding behind. Builds always start from the original disc.)
    """

    def view(evs: list[events.Event]):
        return [(list(ev.code()), [(t.pair, t.words, t.voice, t.tail) for t in ev.texts]) for ev in evs]

    reps = map_replacements(read_tsv(tsv))
    rng = random.Random(4)
    ok = n_maps = n_texts = 0
    for p in events.map_files(disc):
        name = events.map_name(p)
        _, slot = events.load_slot(p)
        if slot is None:
            continue
        n_maps += 1
        mine = reps.get(name, {})
        orig = events.parse_slot(slot)
        expected = {(ev.index, t.pair) for ev in orig for t in ev.texts}
        good = set(mine) == expected and events.rewrite_slot(slot, mine) == slot
        if good and stress and mine:
            grown = {k: w + [rng.randrange(0x600) for _ in range(rng.randint(1, 40))] for k, w in mine.items()}
            big = events.rewrite_slot(slot, grown)
            want = [(code, [(p, grown[(ev.index, p)], v, tl) for p, _, v, tl in ts])
                    for ev, (code, ts) in zip(orig, view(orig))]
            good = (view(events.parse_slot(big)) == want
                    and view(events.parse_slot(events.rewrite_slot(big, mine))) == view(orig))
        ok += good
        n_texts += len(mine)
        if not good:
            log(f"  FAIL {name}")
    sys_path = (disc or config.DISC) / "cdimg" / SYSDATA
    sysdata = sys_path.read_bytes()
    mine = reps.get(SYS_EVENTS, {})
    n_maps += 1
    n_texts += len(mine)
    want = {(ev.index, t.pair) for ev in sys_events(sysdata) for t in ev.texts}
    if set(mine) == want and patch_sysdata(sysdata, mine) == sysdata:
        ok += 1
    else:
        log(f"  FAIL {SYS_EVENTS}")
    log(f"check: {ok}/{n_maps} maps round-trip byte-identical ({n_texts} texts"
        f"{', grow/shrink stress included' if stress else ''})")
    all_texts = read_tsv(tsv)
    c = codec()
    sys_ok = systext.check(all_texts, c.encode, disc, stress, log)
    log(f"check: system surfaces {'all ok' if sys_ok else 'FAILED'} ({len(systext.SURFACES)} surfaces)")
    return ok == n_maps and sys_ok


def run_extract(out: Path, do_check: bool, stress: bool) -> int:
    write_tsv(out)
    if do_check:
        return 0 if check(out, stress=stress) else 1
    return 0


def member_path(map_name: str) -> str:
    """DFI path of a map member inside cdimg0.img."""
    return f"map_gz/M_{map_name}.bin.gz"


def default_tsv() -> Path:
    return config.WORK / "text" / "ja.tsv"

