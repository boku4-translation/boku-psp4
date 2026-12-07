"""Our Latin font: source parsing, cell allocation, injection into the game font, previews.

Source files (committed, our own work): font/latin.txt (shapes and widths, format in its header),
font/compose.tsv (accented letters built from marks), font/charmap.tsv (character -> glyph cell).
The game's fonts (research/glyphs.md) are patched only in build/; nothing game-derived is committed.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from boku4 import config, font
from boku4.containers import Ofs3

FONT_DIR = config.ASSETS / "font"
LATIN = FONT_DIR / "latin.txt"
COMPOSE = FONT_DIR / "compose.tsv"
CHARMAP = FONT_DIR / "charmap.tsv"
TWINS = FONT_DIR / "twins.tsv"
CELLS = 2048
FULLWIDTH_FIRST = 0x034           # 0-9, A-Z, a-z
BLANK_FIRST, BLANK_LAST = 0x771, 0x7FF
KANJI_FIRST = 0x117
MULTI_CELL = range(0x5C2, 0x5D7)  # words spanning several cells: never ours
_LEVEL = {".": 0, "#": 15, "+": 9, "-": 5}
_LEVEL.update({c: int(c, 16) for c in "123456789abcdef"})
ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"

Glyph = tuple[np.ndarray, int]   # (16x16 uint8 ink 0..15, advance px)


@dataclass
class Raw:
    ink: np.ndarray
    width: int
    anchor: str


def charset() -> list[str]:
    """Every character the font must provide, in code-point order."""
    cps = list(range(0x20, 0x7F)) + list(range(0xA1, 0x100)) + list(range(0x100, 0x180))
    cps += [0x2018, 0x2019, 0x201C, 0x201D, 0x2026, 0x2013, 0x2014, 0x2022]
    return [chr(c) for c in sorted(cps)]


def _key(tok: str) -> int | str:
    return int(tok[2:], 16) if tok.startswith("U+") else tok


def parse_latin(text: str) -> dict[int | str, Raw]:
    out: dict[int | str, Raw] = {}
    cur: tuple[int | str, dict[str, str]] | None = None
    rows: list[str] = []

    def flush() -> None:
        nonlocal cur, rows
        if cur is None:
            return
        key, attrs = cur
        top = int(attrs.get("top", 0))
        if key in out:
            raise ValueError(f"latin.txt: {key!r} defined twice")
        ink = np.zeros((16, 16), np.uint8)
        if top + len(rows) > 16:
            raise ValueError(f"latin.txt: {key!r} runs past row 15")
        for i, r in enumerate(rows):
            if len(r) > 16:
                raise ValueError(f"latin.txt: {key!r} row {i} is wider than 16")
            for x, ch in enumerate(r):
                ink[top + i, x] = _LEVEL[ch]
        out[key] = Raw(ink, int(attrs.get("width", 0)), attrs.get("anchor", "center"))
        cur, rows = None, []

    for line in text.splitlines():
        line = line.rstrip()
        if line.startswith(";"):
            continue
        if not line:
            flush()
            continue
        if line[0] in "U@":
            flush()
            tok, *rest = line.split()
            cur = (_key(tok), dict(a.split("=") for a in rest))
        else:
            if cur is None:
                raise ValueError(f"latin.txt: stray row {line!r}")
            bad = set(line) - set(_LEVEL)
            if bad:
                raise ValueError(f"latin.txt: bad row characters {bad} in {cur[0]!r}")
            rows.append(line)
    flush()
    return out


def _bbox_cols(ink: np.ndarray, width: int) -> tuple[int, int]:
    cols = np.where(ink.any(0))[0]
    return (int(cols[0]), int(cols[-1])) if len(cols) else (0, max(width - 1, 0))


def compose(base: Raw, mark: Raw | None, dx: int, dy: int) -> Glyph:
    if mark is None:
        return base.ink.copy(), base.width
    bl, br = _bbox_cols(base.ink, base.width)
    ml, mr = _bbox_cols(mark.ink, 0)
    if mark.anchor == "center":
        off = (bl + br) // 2 - (ml + mr) // 2
    elif mark.anchor == "left":
        off = bl - ml
    else:
        off = br - mr
    off += dx
    shift = max(0, -(off + ml))
    canvas = np.zeros((16, 32), np.uint8)
    canvas[:, shift:shift + 16] = base.ink
    ys, xs = np.nonzero(mark.ink)
    for y, x in zip(ys, xs):
        yy, xx = y + dy, x + off + shift
        if not (0 <= yy < 16 and 0 <= xx < 32):
            raise ValueError("composed mark falls outside the cell")
        canvas[yy, xx] = max(canvas[yy, xx], mark.ink[y, x])
    last = int(np.where(canvas.any(0))[0][-1])
    if last > 15:
        raise ValueError("composed glyph is wider than the cell")
    return canvas[:, :16].copy(), max(base.width + shift, last + 2)


def load_glyphs(latin: Path = LATIN, comp: Path = COMPOSE) -> dict[str, Glyph]:
    """{char: (16x16 ink, advance)} for the whole charset (hand-drawn + composed)."""
    raw = parse_latin(latin.read_text(encoding="utf-8"))
    out: dict[str, Glyph] = {chr(k): (v.ink, v.width) for k, v in raw.items() if isinstance(k, int)}
    for line in comp.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        c, b, m, dx, dy = line.split("\t")
        base = raw[_key(b)]
        out[chr(int(c[2:], 16))] = compose(base, None if m == "-" else raw[m], int(dx), int(dy))
    missing = [c for c in charset() if c not in out]
    if missing:
        raise ValueError("missing glyphs: " + " ".join(f"U+{ord(c):04X}" for c in missing))
    extra = [c for c in out if c not in set(charset())]
    if extra:
        raise ValueError("glyphs outside the charset: " + " ".join(f"U+{ord(c):04X}" for c in extra))
    return {c: out[c] for c in charset()}


# ---------------------------------------------------------------- cell allocation

def cell_usage(ja_tsv: Path, table: dict[int, tuple[str, str]] | None = None) -> np.ndarray:
    """How often each cell appears in map text (work/text/ja.tsv: game text, local only)."""
    from boku4 import textcodec
    from boku4.events import PAGE

    codec = textcodec.Codec(table or font.load_table())
    use = np.zeros(CELLS, np.int64)
    for line in ja_tsv.read_text(encoding="utf-8").splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) < 4 or parts[0].startswith("EBOT:"):   # EBOT: UTF-8 strings, not glyph cells
            continue
        words = codec.encode(parts[3])
        i = 0
        while i < len(words):
            w = words[i]
            if w == PAGE:
                i += 1                      # parameter word
            elif w < 0x8000:
                use[w] += 1
            i += 1
    return use


SURFACE_DIRS = ("system/", "musi/", "kesigomu/", "subgame/", "sound/aq/")   # glyph text outside maps


def _leaves(b: bytes, depth: int = 0):
    from boku4.containers import Ofs3, kind, parse_gzip, parse_gzx

    k = kind(b)
    if k in ("gzip", "gzx"):
        yield from _leaves((parse_gzip if k == "gzip" else parse_gzx)(b).data, depth + 1)
    elif k == "ofs3" and depth < 6:
        o = Ofs3(b)
        for i, e in enumerate(o.entries):
            if e.size:
                yield from _leaves(o.child(i), depth + 1)
    else:
        yield b


def surface_usage(disc: Path | None = None, table: dict[int, tuple[str, str]] | None = None) -> np.ndarray:
    """Cell usage in glyph text outside map dialogue (research/surfaces.tsv: menus, diaries, minigames,
    AQ quiz). A heuristic scan of every container leaf under SURFACE_DIRS: runs of >= 2 cells ending in
    0x8000/0x8001 of which 80% are labeled glyphs. False hits only make a cell look used (conservative)."""
    import struct

    labeled = {i for i, (ch, conf) in (table or font.load_table()).items() if ch and conf != "unsure"}
    use = np.zeros(CELLS, np.int64)
    root = (disc or config.DISC) / "cdimg"
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if not p.is_file() or not rel.startswith(SURFACE_DIRS):
            continue
        try:
            leaves = list(_leaves(p.read_bytes()))
        except Exception:      # not a container we parse: scan the file as is
            leaves = [p.read_bytes()]
        for b in leaves:
            w = struct.unpack_from(f"<{len(b) // 2}H", b, 0)
            cur: list[int] = []
            i = 0
            while i < len(w):
                x = w[i]
                if x in (0x8000, 0x8001):
                    if len(cur) >= 2 and sum(c in labeled for c in cur) >= 0.8 * len(cur):
                        for c in cur:
                            use[c] += 1
                    cur = []
                elif x == 0x8002:
                    i += 1
                elif x < CELLS:
                    cur.append(x)
                else:
                    cur = []
                i += 1
    return use


def build_charmap(usage: np.ndarray) -> tuple[dict[str, int], dict[str, int]]:
    """Allocate cells. Returns (charmap, per-step counts)."""
    cm: dict[str, int] = {}
    for k, ch in enumerate(ALNUM):
        cm[ch] = FULLWIDTH_FIRST + k
    rest = [c for c in charset() if c not in cm]
    blanks = list(range(BLANK_FIRST, BLANK_LAST + 1))
    n_blank = min(len(rest), len(blanks))
    for ch, cell in zip(rest[:n_blank], blanks):
        cm[ch] = cell
    spill = rest[n_blank:]
    taken = set(cm.values())
    cand = [c for c in range(KANJI_FIRST, BLANK_FIRST)
            if c not in MULTI_CELL and c not in taken]
    cand.sort(key=lambda c: (int(usage[c]), c))
    for ch, cell in zip(spill, cand):
        cm[ch] = cell
    if len(spill) > len(cand):
        raise ValueError("not enough cells")
    return cm, {"fullwidth": len(ALNUM), "blank": n_blank, "kanji": len(spill)}


def validate_charmap(cm: dict[str, int]) -> None:
    """Raises on a collision, a missing character or a cell outside the allowed ranges."""
    if sorted(cm) != sorted(charset()):
        raise ValueError("charmap does not cover exactly the charset")
    cells = list(cm.values())
    if len(set(cells)) != len(cells):
        raise ValueError("two characters share a glyph cell")
    for ch, cell in cm.items():
        if ch in ALNUM:
            if cell != FULLWIDTH_FIRST + ALNUM.index(ch):
                raise ValueError(f"{ch!r} must use its full-width Latin cell")
        elif not (KANJI_FIRST <= cell <= BLANK_LAST) or cell in MULTI_CELL:
            raise ValueError(f"U+{ord(ch):04X} uses forbidden cell 0x{cell:03X}")


def write_charmap(cm: dict[str, int], path: Path = CHARMAP) -> None:
    lines = ["# Latin character -> glyph cell (hex). Generated by `boku4 font --charmap`; our data, CC BY-SA 4.0.",
             "# Policy: 0-9A-Za-z take the full-width Latin cells 0x034-0x071; the rest fill the blank cells",
             "# 0x771-0x7FF in code-point order, then the least-used kanji cells (zero uses first, never < 0x117",
             "# or 0x5C2-0x5D6)."]
    lines += [f"U+{ord(ch):04X}\t{cell:03X}" for ch, cell in sorted(cm.items())]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


# Plain twins (S08 part 7): the dialogue cells are bold and outlined in black, which reads well in white
# on the dialogue shade but turns into a black blob when a menu draws them in a dark colour on a light
# panel (the colour multiplies the white texels; the outline stays black). Every inked Latin character
# also gets a plain twin cell (the source shape, white alpha steps only, 1 px in like `placed`), and the
# VWF hooks draw the twin, with its own advance, when the text item's colour is dark (asm/vwf.asm).

def build_twins(cm: dict[str, int], usage: np.ndarray, glyphs: dict[str, Glyph],
                avoid: set[int] = frozenset()) -> dict[str, int]:
    """Twin cells from cells no Japanese text uses (lowest first). There are not enough for every
    character (S08: 110 free, 325 inked), so printable ASCII comes first (it must all fit), then the
    other characters by how often our system text (translation/en/sys-*.tsv) uses them; the rest keep
    their outlined cell in dark text too."""
    taken = set(cm.values()) | set(avoid)
    cand = [c for c in range(KANJI_FIRST, BLANK_FIRST)
            if c not in MULTI_CELL and c not in taken and int(usage[c]) == 0]
    inked = [ch for ch in cm if glyphs[ch][0].any()]
    ascii_ = sorted(ch for ch in inked if ord(ch) < 0x7F)
    if len(ascii_) > len(cand):
        raise ValueError(f"not enough free cells for plain ASCII twins ({len(ascii_)} > {len(cand)})")
    freq: dict[str, int] = {}
    for f in sorted((config.ASSETS / "translation" / "en").glob("sys-*.tsv")):
        for ch in f.read_text(encoding="utf-8"):
            freq[ch] = freq.get(ch, 0) + 1
    rest = sorted((ch for ch in inked if ord(ch) >= 0x7F and freq.get(ch)), key=lambda ch: (-freq[ch], ch))
    chars = sorted(ascii_ + rest[:len(cand) - len(ascii_)])
    return _stack_clear(chars, cand, cm, glyphs)


def _stack_clear(chars: list[str], cand: list[int], cm: dict[str, int], glyphs: dict[str, Glyph]) -> dict[str, int]:
    """Twin cells so that no glyph sits directly above or below one whose ink reaches the shared edge:
    upscaled filtering samples one texel past a sprite's top or bottom, so a descender in the cell above
    showed as a dash over the glyph below (S12: "j" over "p" in red diary text). Glyphs with ink in their
    top or bottom row go first; a dialogue cell (outlined, 1 px wider) counts from rows 1 and 14."""
    row = font.PER_ROW
    edge = {ch: (bool(glyphs[ch][0][0].any()), bool(glyphs[ch][0][15].any())) for ch in chars}
    fixed = {c: (bool(glyphs[ch][0][:2].any()), bool(glyphs[ch][0][14:].any())) for ch, c in cm.items()}
    got: dict[int, tuple[bool, bool]] = {}

    def clash(c: int, top: bool, bottom: bool) -> bool:
        up, down = got.get(c - row) or fixed.get(c - row), got.get(c + row) or fixed.get(c + row)
        return bool((up and (up[1] or top)) or (down and (down[0] or bottom)))
    out: dict[str, int] = {}
    free = list(cand)
    for ch in sorted(chars, key=lambda ch: (not any(edge[ch]), chars.index(ch))):
        top, bottom = edge[ch]
        c = next((c for c in free if not clash(c, top, bottom)), free[0])
        free.remove(c)
        out[ch] = c
        got[c] = (top, bottom)
    return dict(sorted(out.items()))


def write_twins(tw: dict[str, int], path: Path = TWINS) -> None:
    lines = ["# Latin character -> plain twin cell (hex), drawn for dark text (asm/vwf.asm). Generated by",
             "# `boku4 font --charmap` from cells no Japanese text uses; our data, CC BY-SA 4.0."]
    lines += [f"U+{ord(ch):04X}\t{cell:03X}" for ch, cell in sorted(tw.items())]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def twins_bin(cm: dict[str, int], tw: dict[str, int]) -> bytes:
    """2048 u16 (little-endian), one per cell: the twin of our cell, 0 = none."""
    out = [0] * CELLS
    for ch, cell in tw.items():
        out[cm[ch]] = cell
    return struct.pack(f"<{CELLS}H", *out)


def load_charmap(path: Path = CHARMAP) -> dict[str, int]:
    cm = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            c, cell = line.split("\t")
            cm[chr(int(c[2:], 16))] = int(cell, 16)
    return cm


# ---------------------------------------------------------------- widths

def widths_bin(glyphs: dict[str, Glyph], cm: dict[str, int],
               tw: dict[str, int] | None = None, plain: dict[str, Glyph] | None = None) -> bytes:
    """2048 bytes, one per cell. 0 = not ours. Ours: advance px; bit 7 set when the glyph has no ink.
    Twin cells (`tw`) get the advance of `plain`."""
    out = bytearray(CELLS)
    cells = [(cm[ch], glyphs[ch], ch) for ch in cm] + [(c, plain[ch], ch) for ch, c in (tw or {}).items()]
    for cell, (ink, w), ch in cells:
        if not 1 <= w <= 127:
            raise ValueError(f"U+{ord(ch):04X}: width {w} out of range")
        out[cell] = w | (0 if ink.any() else 0x80)
    return bytes(out)


# ---------------------------------------------------------------- PIM2 / OFS3 writing

def swizzle(lin: np.ndarray) -> bytes:
    """Inverse of font.unswizzle: (h, width_bytes) -> 16-byte x 8-row blocks, row-major."""
    h, wb = lin.shape
    return lin.reshape(h // 8, 8, wb // 16, 16).transpose(0, 2, 1, 3).tobytes()


def pim2_write_4bpp(b: bytes, px: np.ndarray) -> bytes:
    """Replace the image of a single-picture swizzled 4bpp PIM2 (header and CLUT are kept)."""
    pic = 0x10
    img_size = struct.unpack_from("<I", b, pic + 8)[0]
    hdr_size = struct.unpack_from("<H", b, pic + 12)[0]
    w, h = struct.unpack_from("<HH", b, pic + 0x14)
    if px.shape != (h, w) or b[pic + 0x13] != 4:
        raise ValueError("image shape or type does not match the PIM2")
    lin = (px[:, 0::2] | (px[:, 1::2] << 4)).astype(np.uint8)
    img = swizzle(lin)
    if len(img) != img_size:
        raise ValueError("unexpected PIM2 image size")
    start = pic + hdr_size
    return b[:start] + img + b[start + img_size:]


# Cell borders: scaled text (the diary captions) and upscaled rendering in PPSSPP sample one texel
# past a sprite's edge, so a texel in the next cell's column 0 showed as a thin bar after the last
# glyph of a line (S08). Our glyphs are therefore placed one column in (column 0 and 15 empty), and
# the facing edge column of a Japanese neighbour cell is cleared (research/renderer.md "Cell borders").

def placed(ink: np.ndarray, dx: int = 1) -> np.ndarray:
    """A 16x16 cell with `ink` moved `dx` px right; refuses ink that would reach column 15."""
    if ink[:, 16 - dx - 1:].any():
        raise ValueError("glyph too wide for a clear cell border")
    cell = np.zeros_like(ink)
    cell[:, dx:] = ink[:, :16 - dx]
    return cell


def clear_borders(pages: dict[int, np.ndarray], cells: set[int], get_page) -> None:
    """Clear the edge facing each of our cells in its neighbours that are not ours: column 0 of the
    cell after, column 15 of the cell before, row 0 of the cell below, row 15 of the cell above
    (same page and row of the atlas only). `get_page(p)` loads a page into `pages` on first use."""
    row = font.PER_ROW
    for cell in cells:
        for nb, edge in ((cell + 1, "c0"), (cell - 1, "c15"), (cell + row, "r0"), (cell - row, "r15")):
            if nb in cells or not 0 <= nb < CELLS or nb // font.PER_PAGE != cell // font.PER_PAGE:
                continue
            if edge[0] == "c" and nb // row != cell // row:   # wrapped to another atlas row
                continue
            page, i = divmod(nb, font.PER_PAGE)
            px = pages.get(page)
            if px is None:
                px = pages[page] = get_page(page)
                if px is None:
                    continue
            r, c = divmod(i, font.PER_ROW)
            blk = px[r * 16:r * 16 + 16, c * 16:c * 16 + 16]
            if edge == "c0":
                blk[:, 0] = 0
            elif edge == "c15":
                blk[:, 15] = 0
            elif edge == "r0":
                blk[0] = 0
            else:
                blk[15] = 0


def inject(ofs3: bytes, glyphs: dict[str, Glyph], cm: dict[str, int]) -> bytes:
    """Write our glyph cells into a font OFS3 (def_font.bin or sysdata.bin[3]), one column in, and
    clear the facing border column of their Japanese neighbours; all other pixels stay."""
    if not cm:
        return ofs3
    o = Ofs3(ofs3)
    pages: dict[int, np.ndarray] = {}

    def get_page(p: int) -> np.ndarray | None:
        if p >= len(o.entries) or o.child(p)[:4] != b"PIM2":
            return None
        return font.pim2_4bpp(o.child(p)).copy()

    for ch, cell in cm.items():
        page, i = divmod(cell, font.PER_PAGE)
        if page not in pages:
            pages[page] = get_page(page)
        r, c = divmod(i, font.PER_ROW)
        pages[page][r * 16:r * 16 + 16, c * 16:c * 16 + 16] = placed(glyphs[ch][0])
    clear_borders(pages, set(cm.values()), get_page)
    return o.rewrite({p: pim2_write_4bpp(o.child(p), px) for p, px in pages.items() if px is not None})


# ---------------------------------------------------------------- dialogue style (S06 "G")
#
# The dialogue font (sysdata.bin[3]) gets our glyphs bold, with a 1 px black outline baked into
# each cell. Both of its pages have a 16-entry palette of white at rising alpha, and the game uses
# it as stored (research/renderer.md), so we rewrite it as 11 white steps and 4 black steps and
# remap every Japanese texel to the nearest white step. The engine still draws its own shadow.

WHITE_STEPS = 11                       # palette indices 1..11
BLACK = 15                             # palette indices 12..15 are black; the outline uses 15
BLACK_ALPHA = (0x40, 0x80, 0xC0, 0xFF)
DIALOGUE_ADVANCE = 2                   # bold (+1) and 1 px between outlines (+1)


def pim2_clut(b: bytes) -> tuple[int, np.ndarray]:
    """(offset, 16x4 RGBA) of a single-picture PIM2's 32-bit CLUT."""
    pic = 0x10
    clut_size, img_size, hdr = struct.unpack_from("<IIH", b, pic + 4)
    if clut_size != 64 or b[pic + 0x12] != 3:
        raise ValueError("expected a 16-entry 32-bit CLUT")
    at = pic + hdr + img_size
    return at, np.frombuffer(b[at:at + 64], np.uint8).reshape(16, 4).copy()


def dialogue_palette(old: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(new 16x4 RGBA palette, old index -> new index map) for a white alpha-ramp palette."""
    a_old = old[:, 3].astype(int)
    new = np.zeros((16, 4), np.uint8)
    new[0] = (255, 255, 255, 0)
    for j in range(1, WHITE_STEPS + 1):                 # resample the game's own ramp
        new[j] = (255, 255, 255, a_old[round(j * 15 / WHITE_STEPS)])
    for k, a in enumerate(BLACK_ALPHA):
        new[WHITE_STEPS + 1 + k] = (0, 0, 0, a)
    remap = np.zeros(16, np.uint8)
    for i in range(1, 16):
        remap[i] = 1 + int(np.argmin(np.abs(new[1:WHITE_STEPS + 1, 3].astype(int) - a_old[i])))
    return new, remap


def _neighbours(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(pixels with an edge neighbour in mask, pixels with only a diagonal neighbour)."""
    p = np.pad(mask, 1)
    orth = np.zeros_like(mask)
    diag = np.zeros_like(mask)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            sh = p[1 + dy:17 + dy, 1 + dx:17 + dx]
            if dx and dy:
                diag |= sh
            elif dx or dy:
                orth |= sh
    return orth, diag & ~orth


def outlined(g: Glyph, old_alpha: np.ndarray, new_pal: np.ndarray) -> Glyph:
    """Our glyph in the dialogue style (owner pick "Row 3", 2026-11-25), in new palette indices:
    shifted 2 px right (the outline then leaves column 0 clear: "Cell borders" above); bold, the
    added column at 65% so the bold side is soft; a black outline, full on edges and half at corners."""
    ink, width = g
    # shift 2 + bold 1 + outline 1 must end by column 14
    if ink[:, 11:].any():
        raise ValueError("glyph too wide for the dialogue cell")
    alpha = old_alpha[ink].astype(int)                  # the look the plain glyph has in game
    a = np.zeros((16, 16), int)
    a[:, 2:] = alpha[:, :14]
    # bold: every column doubled to the right, except where that would close a 1 px gap
    # (the dots of a diaeresis, the stems of narrow letters)
    grow = (a[:, :15] * 0.65).astype(int)
    grow[:, :14][a[:, 2:16] > 0] = 0
    a[:, 1:] = np.maximum(a[:, 1:], grow)
    solid = a >= 0x80
    white = new_pal[1:WHITE_STEPS + 1, 3].astype(int)
    cell = np.zeros((16, 16), np.uint8)
    on = a > 0
    cell[on] = 1 + np.abs(white[None, :] - a[on][:, None]).argmin(1)
    edge, corner = _neighbours(solid)
    cell[corner & ~solid] = BLACK - 2                   # black, alpha 0x80
    cell[edge & ~solid] = BLACK                         # black, alpha 0xFF
    return cell, width + DIALOGUE_ADVANCE


PLAIN_AA = 0.4   # smoothing texel strength, relative to the weaker of its two neighbours


def smoothed(a: np.ndarray, k: float = PLAIN_AA) -> np.ndarray:
    """Pixel-art anti-aliasing (S08 part 7, owner request): an empty texel in the corner of a diagonal
    step (ink beside it horizontally and vertically, but not in the diagonal between those two) gets
    `k` x the weaker neighbour's alpha. Stems and inner right-angle corners stay crisp."""
    p = np.pad(a, 1)
    out = a.copy()
    for y in range(16):
        for x in range(16):
            if a[y, x]:
                continue
            best = 0
            for dy in (-1, 1):
                for dx in (-1, 1):
                    h, v, d = p[1 + y, 1 + x + dx], p[1 + y + dy, 1 + x], p[1 + y + dy, 1 + x + dx]
                    if h and v and not d:
                        best = max(best, int(min(h, v) * k))
            out[y, x] = best
    return out


def plain_cell(g: Glyph, old_alpha: np.ndarray, new_pal: np.ndarray) -> np.ndarray:
    """A plain twin in new palette indices: the source glyph 1 px in, smoothed, white steps only."""
    a = smoothed(placed(old_alpha[g[0]].astype(int)))
    white = new_pal[1:WHITE_STEPS + 1, 3].astype(int)
    cell = np.zeros((16, 16), np.uint8)
    on = a > 0
    cell[on] = 1 + np.abs(white[None, :] - a[on][:, None]).argmin(1)
    return cell


def inject_dialogue(ofs3: bytes, glyphs: dict[str, Glyph], cm: dict[str, int],
                    tw: dict[str, int] | None = None) -> bytes:
    """The dialogue font with the new palettes, remapped Japanese texels, our outlined glyphs and
    their plain twins."""
    tw = tw or {}
    o = Ofs3(ofs3)
    repl = {}
    for p in range(len(o.entries)):
        b = o.child(p)
        if b[:4] != b"PIM2":
            continue
        at, old = pim2_clut(b)
        new, remap = dialogue_palette(old)
        px = remap[font.pim2_4bpp(b)]
        for ch, cell in cm.items():
            page, i = divmod(cell, font.PER_PAGE)
            if page == p:
                r, c = divmod(i, font.PER_ROW)
                px[r * 16:r * 16 + 16, c * 16:c * 16 + 16] = outlined(glyphs[ch], old[:, 3], new)[0]
        for ch, cell in tw.items():
            page, i = divmod(cell, font.PER_PAGE)
            if page == p:
                r, c = divmod(i, font.PER_ROW)
                px[r * 16:r * 16 + 16, c * 16:c * 16 + 16] = plain_cell(glyphs[ch], old[:, 3], new)
        clear_borders({p: px}, set(cm.values()) | set(tw.values()), lambda _p: None)
        b = pim2_write_4bpp(b, px)
        repl[p] = b[:at] + new.tobytes() + b[at + 64:]
    return o.rewrite(repl)


def dialogue_glyphs(glyphs: dict[str, Glyph]) -> dict[str, Glyph]:
    """Glyphs with the dialogue-style advance (widths.bin is shared by every horizontal item)."""
    return {ch: (ink, w + (DIALOGUE_ADVANCE if ink.any() else 0)) for ch, (ink, w) in glyphs.items()}


def inject_sysdata(sysdata: bytes, glyphs: dict[str, Glyph], cm: dict[str, int], child: int = 3,
                   tw: dict[str, int] | None = None) -> bytes:
    outer = Ofs3(sysdata)
    return outer.rewrite({child: inject_dialogue(outer.child(child), glyphs, cm, tw)})


# ---------------------------------------------------------------- preview

SAMPLES = [
    "The quick brown fox jumps over the lazy dog. 0123456789",
    "Boku's summer vacation: “Wow, look at that sky!” he said—it’s huge…",
    "Crème brûlée, jalapeño, façade, Smörgåsbord, Ærø, Łódź, Český",
    "Zażółć gęślą jaźń • ÀÉÎÕÜ ąęőű ½ © & ? !",
]


def draw_line(canvas: np.ndarray, x: int, y: int, text: str, glyphs: dict[str, Glyph]) -> None:
    """White text with the engine's 1 px dark shadow at (+1,+1) onto an RGB canvas."""
    for ch in text:
        if ch not in glyphs:
            x += 8
            continue
        ink, w = glyphs[ch]
        a = ink.astype(np.float32) / 15
        for dx, dy, col, k in ((1, 1, (0, 0, 0), 0.85), (0, 0, (255, 255, 255), 1.0)):
            ys, xs = np.nonzero(a)
            for yy, xx in zip(ys, xs):
                py, px = y + yy + dy, x + xx + dx
                if 0 <= py < canvas.shape[0] and 0 <= px < canvas.shape[1]:
                    t = a[yy, xx] * k
                    canvas[py, px] = canvas[py, px] * (1 - t) + np.array(col) * t
        x += w


def _panel(bg: np.ndarray, glyphs: dict[str, Glyph], scale: int) -> np.ndarray:
    c = bg.astype(np.float32).copy()
    for i, s in enumerate(SAMPLES):
        draw_line(c, 4, 4 + i * 22, s, glyphs)
    img = np.clip(c, 0, 255).astype(np.uint8)
    return np.kron(img, np.ones((scale, scale, 1), np.uint8)) if scale > 1 else img


def render_preview(path: Path, glyphs: dict[str, Glyph]) -> None:
    from boku4.ppsspp import _png

    chars = charset()
    cols, scale = 24, 4
    rows = -(-len(chars) // cols)
    sheet = np.full((rows * 16 * scale, cols * 16 * scale, 3), (40, 44, 60), np.uint8)
    for k, ch in enumerate(chars):
        ink, w = glyphs[ch]
        r, c = divmod(k, cols)
        big = np.kron(ink, np.ones((scale, scale), np.uint8)).astype(np.float32) / 15
        y0, x0 = r * 16 * scale, c * 16 * scale
        tile = sheet[y0:y0 + 16 * scale, x0:x0 + 16 * scale]
        tile[...] = (46, 50, 68) if (r + c) % 2 else (40, 44, 60)
        tile[:] = (tile * (1 - big[..., None]) + 255 * big[..., None]).astype(np.uint8)
        tile[:, min(w * scale, tile.shape[1] - 1)] = (200, 60, 60)      # advance edge
    W, H = 480, len(SAMPLES) * 22 + 8
    grey = np.full((H, W, 3), (128, 128, 128), np.uint8)
    yy, xx = np.mgrid[0:H, 0:W]
    rng = np.random.default_rng(7)
    busy = np.stack([(np.sin((xx + yy) / 5.0) * 70 + 128), (np.cos((xx - yy) / 7.0) * 70 + 128),
                     ((xx // 6 + yy // 6) % 2) * 120 + 60], -1) + rng.integers(-30, 30, (H, W, 3))
    panels = [_panel(grey, glyphs, 1), _panel(busy, glyphs, 1), _panel(grey, glyphs, 3), _panel(busy, glyphs, 3)]
    width = max(sheet.shape[1], panels[2].shape[1])
    parts = [sheet] + panels
    out = np.full((sum(p.shape[0] + 8 for p in parts), width, 3), 20, np.uint8)
    y = 0
    for p in parts:
        out[y:y + p.shape[0], :p.shape[1]] = p
        y += p.shape[0] + 8
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_png(out.shape[1], out.shape[0], [r.tobytes() for r in out]))


# ---------------------------------------------------------------- verb

def run(do_inject: bool, regen_charmap: bool, ja_tsv: Path | None = None) -> int:
    glyphs = load_glyphs()
    forms: set[int] = set()
    sd_path = config.DISC / "cdimg/system/sysdata.bin"
    if sd_path.is_file():   # the horizontal remap would swap such a cell (research/renderer.md, sysdata.bin[15])
        f15 = Ofs3(sd_path.read_bytes()).child(15)
        forms = set(struct.unpack(f"<{len(f15) // 2}H", f15))
    if regen_charmap or not TWINS.is_file():
        ja = ja_tsv or config.WORK / "text" / "ja.tsv"
        usage = cell_usage(ja) + surface_usage()   # map + system events + other surfaces
        if regen_charmap:
            cm, steps = build_charmap(usage)
            write_charmap(cm)
            print(f"font: wrote {CHARMAP.name}: " + ", ".join(f"{k} {v}" for k, v in steps.items()))
        write_twins(build_twins(load_charmap(), usage, glyphs, forms))
        print(f"font: wrote {TWINS.name}")
    cm = load_charmap()
    tw = load_charmap(TWINS)
    validate_charmap(cm)
    hit = forms & (set(cm.values()) | set(tw.values()))
    if hit:
        raise ValueError(f"charmap or twins use punctuation-form cells {sorted(hit)} (sysdata.bin[15])")
    if set(cm.values()) & set(tw.values()) or set(tw) - set(cm):
        raise ValueError("twins.tsv does not match charmap.tsv: regenerate with `boku4 font --charmap`")
    out = config.BUILD / "font"
    out.mkdir(parents=True, exist_ok=True)
    (out / "widths.bin").write_bytes(widths_bin(dialogue_glyphs(glyphs), cm, tw, glyphs))
    (out / "twins.bin").write_bytes(twins_bin(cm, tw))
    render_preview(config.WORK / "font" / "latin-preview.png", glyphs)
    print(f"font: {len(glyphs)} glyphs, widths -> {out / 'widths.bin'}, preview -> work/font/latin-preview.png")
    if do_inject:
        sd = (config.DISC / "cdimg/system/sysdata.bin").read_bytes()
        (out / "sysdata.bin").write_bytes(inject_sysdata(sd, glyphs, cm, tw=tw))
        df = (config.DISC / font.FONT_PATH).read_bytes()
        (out / "def_font.bin").write_bytes(inject(df, glyphs, cm))
        print(f"font: patched fonts -> {out}")
    return 0
