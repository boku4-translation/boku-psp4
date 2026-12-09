"""Subtitle rows (S14): voice clips no text carries, and the movies' speech and lyrics.

Ids: `VOX:<clip>` for a voice clip (D-038; the clip name is unique across banks) and
`MOV:<movie>:<nn>` for a movie cue (translation/movie-cues.tsv: start, end, kind; our timing, no
Japanese). Their English lives in translation/<lang>/voice.tsv and movies.tsv. The Japanese is
what Whisper heard (boku4 whisper), written to the local work/voice/ja.tsv by `boku4 voice
--subtitles`, and joined in like the game text: never committed.
"""

from __future__ import annotations

import csv
import json
import struct
import unicodedata
from dataclasses import dataclass, replace
from pathlib import Path

from boku4 import config

CUES = config.ASSETS / "translation" / "movie-cues.tsv"
SOURCE = config.WORK / "voice" / "ja.tsv"
VOX, MOV = "VOX", "MOV"
KINDS = {VOX: "voice", MOV: "movie"}       # Japanese.day value -> translation file voice.tsv / movies.tsv
FILES = {"voice": "voice.tsv", "movie": "movies.tsv"}
NO_SPEECH = 0.6                             # Whisper segments above this are music or noise


def is_sub(i: str) -> bool:
    return i.split(":", 1)[0] in KINDS


@dataclass
class Cue:
    id: str
    start: float
    end: float
    kind: str           # speech | lyric (D-037.1: lyrics are styled apart) | sign (D-040.1: a burned-in sign)
                        # | credit (D-041: a burned-in staff credit, one smaller line at the very bottom)
    side: str = ""      # credit only: "left" or "right" keeps it clear of the card's burned-in names (D-046.4)


def cues() -> list[Cue]:
    with CUES.open(encoding="utf-8", newline="") as f:
        return [Cue(r["id"], float(r["start"]), float(r["end"]), r["kind"], r.get("side") or "")
                for r in csv.DictReader(f, delimiter="\t")]


def _has_words(text: str) -> bool:
    """At least two letters: a line, a call or a cheer, not a breath or a grunt (D-038)."""
    return sum(unicodedata.category(c)[0] == "L" for c in text) >= 2


def _heard(path: Path) -> dict[str, list[dict]]:
    """wav file name -> Whisper segments (speech only)."""
    out = {}
    if path.is_file():
        for ln in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(ln)
            out[r["file"].split("/")[-1]] = [s for s in r["segments"] if s["no_speech_prob"] < NO_SPEECH]
    return out


def write_source(log=print) -> int:
    """work/voice/ja.tsv: id, kind, seconds, Japanese, for every subtitle id with words."""
    voice = config.WORK / "voice"
    clips = voice / "clips.tsv"
    if not clips.is_file():
        raise config.ConfigError("work/voice/clips.tsv missing: run `boku4 voice` first")
    heard = _heard(voice / "whisper.jsonl")
    timed = _heard(voice / "movies-timed.jsonl")
    rows: list[tuple[str, str, str, str]] = []
    seen = set()
    with clips.open(encoding="utf-8", newline="") as f:
        for c in csv.DictReader(f, delimiter="\t"):
            if c["kind"] not in ("voice-only", "bank-only") or c["name"] in seen:
                continue
            seen.add(c["name"])
            text = " ".join(s["text"] for s in heard.get(c["wav"], []))
            if _has_words(text):
                rows.append((f"{VOX}:{c['name']}", "voice", c["seconds"], text))
    for cue in cues():
        movie = cue.id.split(":")[1]
        segs = timed.get(f"{movie}.wav") or timed.get(f"{movie.split('_')[0]}_1.wav", [])
        text = " ".join(s["text"] for s in segs if abs(s["start"] - cue.start) < 0.05)
        if cue.kind in ("sign", "credit"):
            text = f"({cue.kind})"     # burned-in picture text, not speech: no transcript (D-040.1, D-041)
        rows.append((cue.id, "movie", f"{cue.end - cue.start:.2f}", text))
    SOURCE.write_text("id\tkind\tseconds\ttext\n" + "".join("\t".join(r) + "\n" for r in rows),
                      encoding="utf-8", newline="\n")
    n_vox = sum(r[1] == "voice" for r in rows)
    log(f"subtitles: {n_vox} voice clips with words, {len(rows) - n_vox} movie cues -> "
        f"{SOURCE}")
    missing = [r[0] for r in rows if r[1] == "movie" and not r[3]]
    if missing:
        log(f"  {len(missing)} cues with no transcript (run `boku4 whisper --timed`?): {', '.join(missing[:5])}")
    return len(rows)


def extend(text: dict, group: dict, members: dict, order: list, day: dict) -> None:
    """Add the local subtitle source to a Japanese table (no-op when it was never written)."""
    if not SOURCE.is_file():
        return
    with SOURCE.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            i = r["id"]
            text[i], group[i] = r["text"], f"sub:{i}"     # each subtitle is its own group
            members[group[i]] = [i]
            order.append(i)
            day[i] = r["kind"]


# ---------------------------------------------------------------- the movie overlay's data (task 5)
# `build --lang` renders every translated cue of movies.tsv with our Latin font and packs it into
# build/subs/subs.bin, which asm/subs.asm includes; at run time the hook after each decoded movie frame
# blends the cues whose time span holds the frame's pts into the frame (research/surfaces.md "Movies").
# Our bytes only: our font's pixels and our English.

PTS = 90000                     # PSMF timestamps tick at 90 kHz
SCREEN_W, SCREEN_H = 480, 272
BOTTOM = 8                      # px between a speech cue's last row and the screen's lower edge
TOP = 8                         # lyric and sign cues sit at the top (fansub style, D-037.1, D-040.1)
FILL = {"speech": (255, 255, 255), "lyric": (255, 236, 150)}   # lyrics: warm yellow, apart from speech
# Movie table order (0x08AA6110, 11 records): mv01, mv03, mv02_1..5, then mv01 four more times.
TABLE = ["mv01", "mv03", "mv02_1", "mv02_2", "mv02_3", "mv02_4", "mv02_5", "mv01", "mv01", "mv01", "mv01"]
CUE_SIZE = 24                   # u32 start, u32 end, u16 x, y, w, h, u32 data, u32 palette (offsets from the pack's start)
LEVELS = 4                      # alpha and fill levels each: a pixel is one nibble (alpha * 4 + fill)
CREDIT_SCALE = 0.8              # credit lines are smaller than speech (D-041.2)
CREDIT_BOTTOM = 4               # px under the lowest credit line
CREDIT_GAP = 2                  # px between stacked credit lines, and above them to a lifted speech cue
CREDIT_SLOTS = 4                # at most this many credit lines at once (D-041.4)
CREDIT_MAX_PX = 550             # a credit line wraps here in font px: 440 px on screen after CREDIT_SCALE
CREDIT_SIDE = 8                 # px from the screen edge for a credit cue with side left/right (D-046.4)


def _shift(a, dx: int, dy: int):
    import numpy as np
    out = np.zeros_like(a)
    h, w = a.shape
    out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = a[max(-dy, 0):h - max(dy, 0), max(-dx, 0):w - max(dx, 0)]
    return out


def words(text: str, layout, credit: bool = False) -> list[int]:
    """A cue's text as wrapped words: speech and lyrics at the dialogue box width, a credit line at
    CREDIT_MAX_PX (it is drawn smaller). `render` and `lint` both wrap through here."""
    from boku4 import translation, vwf

    box = replace(layout.box, max_width=CREDIT_MAX_PX) if credit else layout.box
    return vwf.wrap(translation.cells(text, layout.charmap), layout.charmap[" "], layout.widths, box)


def render(text: str, layout, glyphs, credit: bool = False) -> "tuple[np.ndarray, np.ndarray]":
    """One cue -> (alpha, fill) float maps in 0..1, rows centred, cropped to the ink plus the outline.
    The dialogue look (D-008.1): bold at 65%, a 1 px black outline, the engine's drop shadow at (+1, +1)."""
    import numpy as np
    from boku4 import translation, vwf

    box = replace(layout.box, x=0, y=0, max_width=10_000, lines_per_page=99)
    placed = [p for page in vwf.pages(words(text, layout, credit) + [vwf.END], layout.widths, box) for p in page]
    back = {cell: ch for ch, cell in layout.charmap.items()}
    rows: dict[int, list[tuple[int, int]]] = {}
    for cell, x, y in placed:
        rows.setdefault(y, []).append((cell, x))
    pitch = layout.box.line_pitch
    width = 4 + max(x + 16 for cell, x, _ in placed)
    ink = np.zeros((len(rows) * pitch + 4, width + 24), np.float32)
    for r, y in enumerate(sorted(rows)):
        cells = rows[y]
        right = max(x + (layout.widths.advance(c, layout.box.fixed_advance)) for c, x in cells)
        off = 2 + (width - right) // 2
        for cell, x in cells:
            g = glyphs.get(back.get(cell, ""))
            if g is not None:
                ink[2 + r * pitch:2 + r * pitch + 16, off + x:off + x + 16] = np.maximum(
                    ink[2 + r * pitch:2 + r * pitch + 16, off + x:off + x + 16], g[0].astype(np.float32) / 15)
    bold = np.maximum(ink, _shift(ink, 1, 0) * 0.65)
    ring = bold.copy()
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            ring = np.maximum(ring, _shift(bold, dx, dy) * (1.0 if dx == 0 or dy == 0 else 0.5))
    alpha = np.maximum(ring, _shift(ring, 1, 1) * 0.6)
    fill = np.divide(bold, alpha, out=np.zeros_like(bold), where=alpha > 0).clip(0, 1)
    ys, xs = np.nonzero(alpha > 0.01)
    y0, y1 = ys.min(), ys.max() + 1
    if credit:
        # Baseline-aligned (D-046.4): every credit line keeps the band of the whole font's ink (plus the
        # 1 px outline and the shadow), not its own ink, so lines stacked from the bottom share a baseline.
        top, bottom = font_band(glyphs)
        y0, y1 = min(y0, 2 + top - 1), max(y1, 2 + (len(rows) - 1) * pitch + bottom + 3)
    sl = (slice(y0, y1), slice(xs.min(), xs.max() + 1))
    return alpha[sl], fill[sl]


def font_band(glyphs) -> tuple[int, int]:
    """(first, last) ink row over the font's ASCII glyphs, in the 16 px cell. A line with a taller accent
    keeps all its ink (render widens the band for it)."""
    import numpy as np

    rows = [np.nonzero(g[0].any(axis=1))[0] for c, g in glyphs.items() if " " <= c <= "~"]
    rows = [r for r in rows if len(r)]
    return min(int(r[0]) for r in rows), max(int(r[-1]) for r in rows)


def shrink(alpha, fill, scale: float):
    """Both maps resampled to `scale` (Lanczos), clipped to 0..1."""
    import numpy as np
    from PIL import Image

    h, w = alpha.shape
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    a = np.asarray(Image.fromarray(alpha, "F").resize(size, Image.LANCZOS)).clip(0, 1)
    # fill is only meaningful under ink: resample fill * alpha and divide again
    fa = np.asarray(Image.fromarray(fill * alpha, "F").resize(size, Image.LANCZOS)).clip(0, 1)
    f = np.divide(fa, a, out=np.zeros_like(a), where=a > 0.02).clip(0, 1)
    return a.astype(np.float32), f.astype(np.float32)


def credit_slots(cues: list["Cue"]) -> dict[int, int]:
    """{index in `cues`: line} for the credit cues: line 0 is the lowest. A line is taken from a cue's start
    to its end, so a caption never moves while it is up; the cues of one card (same start) fill the lines
    in reverse file order, so the card reads top to bottom (D-041.2, D-041.4). Raises ValueError for a
    cue that finds all CREDIT_SLOTS lines taken."""
    slot: dict[int, int] = {}
    for k in sorted((k for k, c in enumerate(cues) if c.kind == "credit"), key=lambda k: (cues[k].start, -k)):
        taken = {slot[j] for j in slot if cues[j].end > cues[k].start}
        free = [s for s in range(CREDIT_SLOTS) if s not in taken]
        if not free:
            raise ValueError(f"{cues[k].id}: more than {CREDIT_SLOTS} credit lines at once at "
                             f"{cues[k].start:.2f}s (D-041.4): start it when a line frees up")
        slot[k] = free[0]
    return slot


def slot_problems(cues: list["Cue"]) -> list[str]:
    """`lint`: every movie's credit cues fit the CREDIT_SLOTS lines, and a side is only on a credit."""
    out = [f"{c.id}: side {c.side!r} (left or right, on a credit cue only)" for c in cues
           if c.side and (c.side not in ("left", "right") or c.kind != "credit")]
    for movie in sorted({c.id.split(":")[1] for c in cues}):
        try:
            credit_slots([c for c in cues if c.id.split(":")[1] == movie])
        except ValueError as e:
            out.append(str(e))
    return out


def placements(items: list[tuple["Cue", int, int]]) -> list[int]:
    """The y of each (cue, width, height) of one movie: lyrics and signs at the top, credit lines on
    fixed lines up from the bottom (`credit_slots`), speech at the bottom, lifted above the credit lines
    that overlap it in time (D-041.2)."""
    ys: list[int] = []
    slots = credit_slots([c for c, _w, _h in items])
    pitch = max((items[k][2] for k in slots), default=0) + CREDIT_GAP
    credit_top = {k: SCREEN_H - CREDIT_BOTTOM - slots[k] * pitch - items[k][2] for k in slots}
    for k, (cue, _w, h) in enumerate(items):
        if cue.kind in ("lyric", "sign"):
            ys.append(TOP)
        elif cue.kind == "credit":
            ys.append(credit_top[k])
        else:
            over = [credit_top[j] for j in credit_top
                    if items[j][0].start < cue.end and cue.start < items[j][0].end]
            ys.append(min(over) - CREDIT_GAP - h if over else SCREEN_H - BOTTOM - h)
    return ys


def palette(rgb: tuple[int, int, int]) -> bytes:
    """16 entries of (u32 premultiplied 0x00BBGGRR, u32 inverse alpha 0..256): out = (dst * inv >> 8) + pre."""
    out = b""
    for a in range(LEVELS):
        for f in range(LEVELS):
            inv = 256 - round(256 * a / (LEVELS - 1))
            keep = (256 - inv) / 256                    # the alpha the blend really applies
            pre = [int(c * f / (LEVELS - 1) * keep) for c in rgb]
            if a == 0:
                pre, inv = [0, 0, 0], 256
            out += struct.pack("<II", pre[0] | pre[1] << 8 | pre[2] << 16, inv)
    return out


def rle(alpha, fill) -> bytes:
    """Nibble pixels (alpha level * 4 + fill level, 0 = clear), run-length coded row-major; runs may
    cross row ends (the asm counts w per row). Byte 0x00-0x7F: (b + 1) clear pixels; 0x80-0xFF: a run of
    ((b >> 4) & 7) + 1 pixels of value b & 15."""
    import numpy as np
    top = LEVELS - 1
    a = np.rint(alpha * top).astype(int)
    f = np.rint(fill * top).astype(int)
    px = np.where(a > 0, a * LEVELS + f, 0).ravel().tolist()
    out = bytearray()
    i = 0
    while i < len(px):
        cap = 128 if px[i] == 0 else 8
        j = i
        while j < len(px) and j - i < cap and px[j] == px[i]:
            j += 1
        out.append(j - i - 1 if px[i] == 0 else 0x80 | (j - i - 1) << 4 | px[i])
        i = j
    return bytes(out)


def pack(lang: str, log=print) -> bytes | None:
    """The overlay data for `lang`'s translated movie cues, or None when none is translated."""
    from boku4 import latinfont, translation

    rows = {r.id: r for r in translation.parse(translation.lang_dir(lang) / FILES["movie"])}
    layout = translation.Layout.load(lang)
    glyphs = latinfont.load_glyphs()
    per: dict[str, list[tuple[Cue, "np.ndarray", "np.ndarray"]]] = {}
    for cue in cues():
        r = rows.get(cue.id)
        if r is None or not r.text or r.text == translation.EMPTY:
            continue
        maps = render(r.text, layout, glyphs, cue.kind == "credit")
        if cue.kind == "credit":
            maps = shrink(*maps, CREDIT_SCALE)
        per.setdefault(cue.id.split(":")[1], []).append((cue, *maps))
    if not per:
        return None
    pal = {k: palette(rgb) for k, rgb in FILL.items()}
    names = list(dict.fromkeys(TABLE))
    head = 8 * len(TABLE)
    pal_at = {k: head + 128 * n for n, k in enumerate(pal)}
    cue_at = head + 128 * len(pal)
    first = {m: cue_at + CUE_SIZE * sum(len(per.get(n, [])) for n in names[:names.index(m)]) for m in names}
    data_at = cue_at + CUE_SIZE * sum(len(v) for v in per.values())
    table, recs, blobs = b"", b"", b""
    for m in TABLE:
        table += struct.pack("<II", first[m], len(per.get(m, [])))
    for m in names:
        items = per.get(m, [])
        ys = placements([(c, a.shape[1], a.shape[0]) for c, a, _ in items])
        for (cue, alpha, fill), y in zip(items, ys):
            h, w = alpha.shape
            x = {"left": CREDIT_SIDE, "right": SCREEN_W - CREDIT_SIDE - w}.get(cue.side, (SCREEN_W - w) // 2)
            blob = rle(alpha, fill)
            recs += struct.pack("<IIHHHHII", round(cue.start * PTS), round(cue.end * PTS), x, y, w, h,
                                data_at + len(blobs), pal_at["lyric" if cue.kind == "lyric" else "speech"])
            blobs += blob + bytes(-len(blob) % 4)
    out = table + b"".join(pal.values()) + recs + blobs
    log(f"movie subtitles: {sum(len(v) for v in per.values())} cues, {len(out)} bytes")
    return out


VOX_REC = 16                    # u32 clip key, u32 length in microseconds, u32 cells offset, u16 x, u16 0


def clip_key(name: str) -> int | None:
    """`DDDDDD_NN` -> DDDDDD * 100 + NN, the number the asm builds from the bank's name string."""
    if len(name) != 9 or name[6] != "_" or not (name[:6] + name[7:]).isdigit():
        return None
    return int(name[:6]) * 100 + int(name[7:])


def bank_clips(data: bytes) -> dict[str, float]:
    """An SGXD bank's named waves -> length in seconds: NAME entries (u32 type << 16 | wave index,
    u32 name offset), WAVE entries of 0x38 bytes (rate +0x0C, samples +0x20). research/surfaces.md "Voice"."""
    out: dict[str, float] = {}
    n_at, w_at = data.find(b"NAME"), data.find(b"WAVE")
    if n_at < 0 or w_at < 0:
        return out
    count, waves = struct.unpack_from("<I", data, n_at + 12)[0], struct.unpack_from("<I", data, w_at + 12)[0]
    for k in range(count):
        kind_index, off = struct.unpack_from("<II", data, n_at + 16 + 8 * k)
        idx = kind_index & 0xFFFF
        if kind_index >> 16 != 0x3000 or idx >= waves or off >= len(data):
            continue
        name = data[off:data.index(b"\0", off)].decode("ascii", "replace")
        rate, samples = struct.unpack_from("<I", data, w_at + 16 + 0x38 * idx + 0x0C)[0], \
            struct.unpack_from("<I", data, w_at + 16 + 0x38 * idx + 0x20)[0]
        if rate:
            out[name] = samples / rate
    return out


def clip_lengths(names: set[str]) -> dict[str, float]:
    """Length of each named clip, read from the imported voice banks (the longest copy wins)."""
    out: dict[str, float] = {}
    for bank in sorted((config.DISC / "cdimg" / "sound" / "voice").glob("*.sgd")):
        for name, secs in bank_clips(bank.read_bytes()).items():
            if name in names:
                out[name] = max(out.get(name, 0.0), secs)
    return out


def shown_for(clip_secs: float, text: str) -> float:
    """How long a VOX line stays up: the clip plus a moment, and at least a reading time
    (1.2 s plus 1 s per 17 characters), since many calls last under a second."""
    return max(clip_secs + 0.4, 1.2 + len(text) / 17)


def vox_pack(lang: str, log=print) -> bytes | None:
    """The VOX subtitle table for `lang` (asm/vox.asm): u32 count, then VOX_REC records sorted by key, then
    each distinct line as game cells ending in 0x8000. x centres the line (our VWF widths)."""
    from boku4 import translation, vwf

    layout = translation.Layout.load(lang)
    rows = [r for r in translation.parse(translation.lang_dir(lang) / FILES["voice"])
            if r.id.startswith(VOX + ":") and r.text and r.text != translation.EMPTY]
    lengths = clip_lengths({r.id[4:] for r in rows})
    recs, texts, at = [], b"", {}
    for r in rows:
        name = r.id[4:]
        key = clip_key(name)
        if key is None or name not in lengths:
            log(f"vox: {r.id} has no clip in the voice banks, skipped")
            continue
        cells = translation.cells(r.text, layout.charmap)
        if r.text not in at:
            at[r.text] = len(texts)
            texts += struct.pack(f"<{len(cells) + 1}H", *cells, 0x8000)
            texts += bytes(-len(texts) % 4)
        x = max(0, (SCREEN_W - vwf.measure(cells, layout.widths, layout.box)) // 2)
        recs.append((key, round(shown_for(lengths[name], r.text) * 1_000_000), at[r.text], x))
    if not recs:
        return None
    recs.sort()
    head = 4 + VOX_REC * len(recs)
    out = struct.pack("<I", len(recs)) + b"".join(
        struct.pack("<IIIHH", k, us, head + off, x, 0) for k, us, off, x in recs) + texts
    log(f"voice subtitles: {len(recs)} clips, {len(at)} lines, {len(out)} bytes")
    return out
