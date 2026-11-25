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
from pathlib import Path

from boku4 import config, events, font
from boku4.containers import GzipMember, build_gzip, parse_gzip
from boku4.textcodec import Codec

HEADER = "id\thash\tvoice\ttext"


def codec() -> Codec:
    return Codec(font.load_table())


def write_tsv(out: Path, disc: Path | None = None, log=print) -> int:
    c = codec()
    rows = [HEADER]
    hashes: Counter[str] = Counter()
    maps = set()
    for mt in events.map_texts(disc):
        hashes[mt.text.digest] += 1
        maps.add(mt.map)
        rows.append(f"{mt.id}\t{mt.text.digest}\t{mt.text.voice}\t{c.decode(mt.text.words)}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    log(f"extract: {len(rows) - 1} texts from {len(maps)} maps, {len(hashes)} unique -> {out}")
    return len(rows) - 1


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
        m, e, p = events.parse_id(tid)
        out.setdefault(m, {})[(e, p)] = c.encode(s)
    return out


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
    log(f"check: {ok}/{n_maps} maps round-trip byte-identical ({n_texts} texts"
        f"{', grow/shrink stress included' if stress else ''})")
    return ok == n_maps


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

