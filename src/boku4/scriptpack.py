"""`boku4 script-pack`: the whole map script in game order, plus the scene table.

Writes (game text: never committed):
  work/script-ja.txt     day -> scene (map:event) -> line, with IDs and speakers. Each distinct
                         line is written once, where it first appears.
  work/text/scenes.tsv   one row per text: id, day, day_src, scene, voiced, dup_of

Day assignment (research/surfaces.md, "Days"): the voice-clip ID's first two digits when they are
1-32; else the event's condition table [1] record (0x0B, var 5, value); else the nearest voiced
line in the same event; else "any". The day variable is only partly decoded, so `day_src` says
which rule gave the day.
"""

from __future__ import annotations

import struct
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from boku4 import config, ebtext, events, systext
from boku4.extract import codec

OPEN = "\u300c\u300e\uff08"   # speaker = text before the first of these: corner bracket, white corner bracket, full-width parenthesis
ANY = 99


def conditions(ev: events.Event) -> list[tuple[int, int, int]]:
    """Event sub-table [1]: (op, var, value) records. Layout: u32 size, u8[3], u8 count, u32, records."""
    t1, t2 = ev.table[1], ev.table[2]
    if not t1:
        return []
    b = ev.raw[t1:t2]
    if len(b) < 12:
        return []
    return [struct.unpack_from("<HHI", b, 12 + 8 * j) for j in range(b[7]) if 12 + 8 * j + 8 <= len(b)]


def voice_day(voice: str) -> int | None:
    d = int(voice[:2]) if voice[:2].isdigit() else 0
    return d if 1 <= d <= 32 else None


@dataclass
class Line:
    id: str
    scene: str
    day: int
    src: str
    voiced: bool
    digest: str
    text: str


def split_speaker(text: str) -> tuple[str, str]:
    """Speaker = the text before the first opening bracket of any kind; empty if the text starts with one."""
    for i, ch in enumerate(text[:12]):
        if ch in OPEN:
            return text[:i], text[i:]
    return "", text


def lines(disc: Path | None = None) -> list[Line]:
    c = codec()
    out: list[Line] = []
    from boku4 import extract

    sources = []
    for p in events.map_files(disc):
        _, slot = events.load_slot(p)
        if slot is not None:
            sources.append((events.map_name(p), events.parse_slot(slot)))
    sources.append((extract.SYS_EVENTS,
                    extract.sys_events(((disc or config.DISC) / "cdimg" / extract.SYSDATA).read_bytes())))
    for name, evs in sources:
        for ev in evs:
            if not ev.texts:
                continue
            cond = [v for op, var, v in conditions(ev) if op == 0x0B and var == 5 and 1 <= v <= 32]
            per = [voice_day(t.voice) if t.voice_ptr else None for t in ev.texts]
            scene = f"{name}:{ev.index:03d}"
            for k, t in enumerate(ev.texts):
                if per[k]:
                    day, src = per[k], "voice"
                elif len(set(cond)) == 1:
                    day, src = cond[0], "cond"
                else:
                    near = [(abs(j - k), d) for j, d in enumerate(per) if d]
                    day, src = (min(near)[1], "near") if near else (ANY, "any")
                out.append(Line(events.text_id(name, ev.index, t.pair), scene, day, src, t.voice_ptr,
                                t.digest, c.decode(t.words)))
    return out


def system_section(out: list[str], disc: Path | None) -> tuple[list[str], int, int]:
    """Append `== System ==` (grouped by surface, one line per distinct text) to `out`; return its
    scenes.tsv rows (day `sys`), the text count and the unique count. After every map line, so the map order stays."""
    c = codec()
    rows, n, first = [], 0, {}
    out.append("\n== System ==")
    scene = None
    for tid, words in systext.all_texts(disc):
        code = tid.split(":", 1)[0]
        h = systext.digest(words)
        dup = first.get(h, "")
        if not dup:
            first[h] = tid
            if code != scene:
                scene = code
                out.append(f"-- {code} ({systext.BY_CODE[code].row}) --")
            out.append(f"{tid} |  | {c.decode(words)}")
        rows.append(f"{tid}\tsys\tsys\t{code}\t0\t{dup}")
        n += 1
    if ebtext.image_path().is_file():       # the EBOOT's own strings, after the disc surfaces
        scene = None
        for tid, h, notation in ebtext.japanese(c):
            dup = first.get(h, "")
            if not dup:
                first[h] = tid
                if scene is None:
                    scene = ebtext.CODE
                    out.append(f"-- {ebtext.CODE} (EBOOT text) --")
                out.append(f"{tid} |  | {notation}")
            rows.append(f"{tid}\tsys\tsys\t{ebtext.CODE}\t0\t{dup}")
            n += 1
    return rows, n, len(first)


def write(script: Path, scenes: Path, disc: Path | None = None, log=print) -> dict:
    ls = lines(disc)
    by_scene: dict[str, list[Line]] = defaultdict(list)
    for ln in ls:
        by_scene[ln.scene].append(ln)
    # a scene's day: the most common day among its lines
    scene_day = {s: Counter(x.day for x in v).most_common(1)[0][0] for s, v in by_scene.items()}
    order = sorted(by_scene, key=lambda s: (scene_day[s], s))

    first_line: dict[str, str] = {}
    out = ["# Boku no Natsuyasumi 4: map script in game order (generated by boku4 script-pack; never commit)",
           "# Format: == Day N ==, -- scene map:event --, then `id | speaker | text`. {n} newline, {p:N} page.",
           "# Each distinct line is written once, where it first appears. Repeats are left out (the scene",
           "# header counts them); work/text/scenes.tsv maps every ID, repeats included, to its first ID."]
    day = None
    rows = ["id\tday\tday_src\tscene\tvoiced\tdup_of"]
    stats: dict[str, Counter] = defaultdict(Counter)
    for s in order:
        v = by_scene[s]
        d = scene_day[s]
        new = []
        for x in v:
            dup = first_line.get(x.digest, "")
            if not dup:
                first_line[x.digest] = x.id
                spk, body = split_speaker(x.text)
                new.append(f"{x.id} | {spk} | {body}")
            rows.append(f"{x.id}\t{'any' if x.day == ANY else x.day}\t{x.src}\t{x.scene}\t{int(x.voiced)}\t{dup}")
            k = "any" if x.day == ANY else f"{x.day:02d}"
            stats[k]["lines"] += 1
            stats[k]["unique"] += not dup
            stats[k]["voiced"] += x.voiced
        if not new:
            continue
        if d != day:
            day = d
            out.append(f"\n== Day {'any (not placed)' if d == ANY else d} ==")
        rep = len(v) - len(new)
        out.append(f"-- {s} --" + (f" (+{rep} repeated)" if rep else ""))
        out += new
    sys_rows, sys_n, sys_unique = system_section(out, disc)
    rows += sys_rows
    text = "\n".join(out) + "\n"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(text, encoding="utf-8", newline="\n")
    scenes.parent.mkdir(parents=True, exist_ok=True)
    scenes.write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    src = Counter(x.src for x in ls)
    cjk = sum(1 for ch in text if ord(ch) >= 0x3000)
    summary = {"lines": len(ls), "unique": len(first_line), "chars": len(text), "cjk_chars": cjk,
               "day_src": dict(src), "per_day": {k: dict(v) for k, v in sorted(stats.items())}}
    log(f"script-pack: {len(ls)} lines ({len(first_line)} unique), {len(text):,} chars "
        f"({cjk:,} CJK) -> {script}")
    log(f"script-pack: system texts {sys_n} ({sys_unique} unique), day 'sys' -> a final == System == section")
    log(f"script-pack: day from voice {src['voice']}, cond {src['cond']}, near {src['near']}, "
        f"unplaced {src['any']}; scene table -> {scenes}")
    return summary


def run(script: Path | None, scenes: Path | None, stats: bool) -> int:
    s = write(script or config.WORK / "script-ja.txt", scenes or config.WORK / "text" / "scenes.tsv")
    if stats:
        print("day\tlines\tunique\tvoiced")
        for k, v in s["per_day"].items():
            print(f"{k}\t{v.get('lines', 0)}\t{v.get('unique', 0)}\t{v.get('voiced', 0)}")
    return 0
