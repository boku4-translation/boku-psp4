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

FONT_DIR = config.REPO / "font"
LATIN = FONT_DIR / "latin.txt"
COMPOSE = FONT_DIR / "compose.tsv"
CHARMAP = FONT_DIR / "charmap.tsv"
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
        if len(parts) < 4:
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


def load_charmap(path: Path = CHARMAP) -> dict[str, int]:
    cm = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            c, cell = line.split("\t")
            cm[chr(int(c[2:], 16))] = int(cell, 16)
    return cm


# ---------------------------------------------------------------- widths

def widths_bin(glyphs: dict[str, Glyph], cm: dict[str, int]) -> bytes:
    """2048 bytes, one per cell. 0 = not ours. Ours: advance px; bit 7 set when the glyph has no ink."""
    out = bytearray(CELLS)
    for ch, cell in cm.items():
        ink, w = glyphs[ch]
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


def inject(ofs3: bytes, glyphs: dict[str, Glyph], cm: dict[str, int]) -> bytes:
    """Write our glyph cells into a font OFS3 (def_font.bin or sysdata.bin[3]); all other pixels stay."""
    if not cm:
        return ofs3
    o = Ofs3(ofs3)
    pages: dict[int, np.ndarray] = {}
    for ch, cell in cm.items():
        page, i = divmod(cell, font.PER_PAGE)
        if page not in pages:
            pages[page] = font.pim2_4bpp(o.child(page)).copy()
        r, c = divmod(i, font.PER_ROW)
        pages[page][r * 16:r * 16 + 16, c * 16:c * 16 + 16] = glyphs[ch][0]
    return o.rewrite({p: pim2_write_4bpp(o.child(p), px) for p, px in pages.items()})


def inject_sysdata(sysdata: bytes, glyphs: dict[str, Glyph], cm: dict[str, int], child: int = 3) -> bytes:
    outer = Ofs3(sysdata)
    return outer.rewrite({child: inject(outer.child(child), glyphs, cm)})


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
    if regen_charmap:
        ja = ja_tsv or config.WORK / "text" / "ja.tsv"
        cm, steps = build_charmap(cell_usage(ja))
        write_charmap(cm)
        print(f"font: wrote {CHARMAP.name}: " + ", ".join(f"{k} {v}" for k, v in steps.items()))
    cm = load_charmap()
    validate_charmap(cm)
    out = config.BUILD / "font"
    out.mkdir(parents=True, exist_ok=True)
    (out / "widths.bin").write_bytes(widths_bin(glyphs, cm))
    render_preview(config.WORK / "font" / "latin-preview.png", glyphs)
    print(f"font: {len(glyphs)} glyphs, widths -> {out / 'widths.bin'}, preview -> work/font/latin-preview.png")
    if do_inject:
        sd = (config.DISC / "cdimg/system/sysdata.bin").read_bytes()
        (out / "sysdata.bin").write_bytes(inject_sysdata(sd, glyphs, cm))
        df = (config.DISC / font.FONT_PATH).read_bytes()
        (out / "def_font.bin").write_bytes(inject(df, glyphs, cm))
        print(f"font: patched fonts -> {out}")
    return 0
