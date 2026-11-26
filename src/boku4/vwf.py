"""Python mirror of the in-game English text layout (research/renderer.md, asm/vwf.asm).

The game's horizontal layout routine with our VWF hook does, per string:
  pen = (x, y); for each u16 word:
    0x8000 end; 0x8002 N end of page (N follows); 0x8001 pen = (x, pen.y + line_pitch);
    0x8008/0x8009 colour switch (no advance); cell 0x000 advance by the fixed advance;
    our blank cell: advance by its width, draw nothing;
    any other cell: draw the 16x16 cell at pen, then advance by its width (ours)
    or the fixed advance (not ours).
The build uses `wrap` to insert 0x8001/0x8002 so every row fits `max_width` and
every page has at most `lines_per_page` rows; lint (S07) uses `measure`.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from boku4 import config

END, NEWLINE, PAGE = 0x8000, 0x8001, 0x8002
COLOUR_ON, COLOUR_OFF = 0x8008, 0x8009
WIDTHS = config.REPO / "build" / "font" / "widths.bin"
LAYOUT = config.REPO / "translation" / "layout.toml"


@dataclass(frozen=True)
class Box:
    x: int
    y: int
    line_pitch: int
    max_width: int
    lines_per_page: int
    fixed_advance: int

    @classmethod
    def load(cls, path: Path = LAYOUT, section: str = "en") -> "Box":
        d = tomllib.loads(path.read_text(encoding="utf-8"))["dialogue"][section]
        return cls(**{k: d[k] for k in cls.__dataclass_fields__})


class Widths:
    """The 2,048-byte table the asm reads: 0 = not ours, bit 7 = blank, low 7 bits = advance."""

    def __init__(self, table: bytes):
        if len(table) != 2048:
            raise ValueError("width table must have 2048 entries")
        self.table = table

    @classmethod
    def load(cls, path: Path = WIDTHS) -> "Widths":
        return cls(path.read_bytes())

    def twinned(self, twins: dict[int, int]) -> "Widths":
        """The widths dark text gets: each cell with a plain twin measures as its twin (asm/vwf.asm)."""
        t = bytearray(self.table)
        for cell, twin in twins.items():
            t[cell] = self.table[twin]
        return Widths(bytes(t))

    def advance(self, cell: int, fixed: int) -> int:
        w = self.table[cell] & 0x7F if cell < 2048 else 0
        return w if w else fixed

    def blank(self, cell: int) -> bool:
        return cell == 0 or (cell < 2048 and bool(self.table[cell] & 0x80))


def pages(words: list[int], w: Widths, box: Box) -> list[list[tuple[int, int, int]]]:
    """Glyph placements per page: [(cell, x, y), ...] exactly as the game draws them."""
    out: list[list[tuple[int, int, int]]] = [[]]
    x, y = box.x, box.y
    i = 0
    while i < len(words):
        c = words[i]
        if c == END:
            break
        if c == PAGE:
            out.append([])
            x, y = box.x, box.y
            i += 2
            continue
        if c == NEWLINE:
            x, y = box.x, y + box.line_pitch
        elif c == NUMBER_FIELD:
            x += advance(c, w, box)
            i += 1                       # the variable word: not a glyph
        elif c >= 0x8000:
            pass
        else:
            if not w.blank(c):
                out[-1].append((c, x, y))
            x += w.advance(c, box.fixed_advance)
        i += 1
    return out


NUMBER_FIELD = 0x800A   # 0x800A var 0x8007 0x8007: up to 3 digits written at run time (research/text-effects.md)
DIGITS = range(0x034, 0x03E)   # the digit cells the game writes (EBOOT table 0x08AC1B90; asm/numbers.asm)


def advance(c: int, w: Widths, box: Box) -> int:
    """Pen advance of one word: control words take none, a number field 3 of the widest digit."""
    if c == NUMBER_FIELD:
        return 3 * max(w.advance(d, box.fixed_advance) for d in DIGITS)
    if c >= 0x8000:
        return 0
    return w.advance(c, box.fixed_advance)


def measure(cells: list[int], w: Widths, box: Box) -> int:
    """Pen advance of a run of cells (control words count 0, a number field's variable word too)."""
    total, skip = 0, False
    for c in cells:
        if not skip:
            total += advance(c, w, box)
        skip = c == NUMBER_FIELD
    return total


def wrap(cells: list[int], space: int, w: Widths, box: Box, page_param: int = 0) -> list[int]:
    """Greedy word wrap of a run of cells into rows and pages.

    Breaks only at `space` cells (dropped at a break). A word wider than a row is
    split by cell. A NEWLINE in the input forces a row break, a bare PAGE (no
    parameter) forces a page break; other control words are kept in place with no
    width. Returns words ready to store (without the 0x8000 end).
    `page_param` is the word after each 0x8002: its page's time in 1/60 s in timed
    (voiced) mode; 0 = from the page's length (asm/pagetime.asm, research/renderer.md).
    """
    pages: list[list[list[int]]] = [[[]]]
    word: list[int] = []

    def rows() -> list[list[int]]:
        return pages[-1]

    def place(wd: list[int]) -> None:
        row = rows()[-1]
        lead = [space] if row else []
        if measure(row + lead + wd, w, box) <= box.max_width:
            row.extend(lead + wd)
            return
        if row:
            rows().append([])
        for c in wd:
            if rows()[-1] and measure(rows()[-1] + [c], w, box) > box.max_width:
                rows().append([])
            rows()[-1].append(c)

    for c in cells:
        if c in (space, NEWLINE, PAGE):
            if word:
                place(word)
            word = []
            if c == NEWLINE:
                rows().append([])
            elif c == PAGE:
                pages.append([[]])
        else:
            word.append(c)
    if word:
        place(word)
    flat: list[tuple[bool, list[int]]] = []   # (starts a page, row)
    for p in pages:
        for k in range(0, len(p), box.lines_per_page):
            for j, row in enumerate(p[k:k + box.lines_per_page]):
                flat.append((j == 0, row))
    out: list[int] = []
    for k, (new_page, row) in enumerate(flat):
        if k:
            out += [PAGE, page_param] if new_page else [NEWLINE]
        out += row
    return out


SHADOW_ALPHA = 0xC0   # the engine's drop shadow: the glyph again at (+1, +1), black, alpha x 0xC0/0xFF


def draw(bg, placed: list[tuple[int, int, int]], atlas, palettes, order: str = "interleaved"):
    """The game's picture of one page over `bg` (H, W, 3 uint8): numpy float result, rounded.

    `atlas` holds palette indices (font.atlas layout), `palettes` one 16x4 RGBA palette per font
    page. Each glyph is two sprites: the shadow (black, alpha x SHADOW_ALPHA) at (+1, +1), then the
    glyph in its palette colours (the item colour is white). `order`: "interleaved" draws shadow,
    glyph, shadow, glyph...; "shadows-first" draws every shadow before any glyph.
    """
    import numpy as np

    from boku4 import font

    img = bg.astype(np.float64).copy()
    h, w = img.shape[:2]

    def blit(cell, x, y, shadow):
        idx = font.glyph(atlas, cell)
        pal = np.asarray(palettes[cell // font.PER_PAGE], np.float64)
        a = pal[idx][..., 3] / 255.0
        rgb = np.zeros((16, 16, 3)) if shadow else pal[idx][..., :3]
        if shadow:
            a = a * SHADOW_ALPHA / 255.0
            x, y = x + 1, y + 1
        y0, x0 = max(y, 0), max(x, 0)
        y1, x1 = min(y + 16, h), min(x + 16, w)
        if y0 >= y1 or x0 >= x1:
            return
        sa = a[y0 - y:y1 - y, x0 - x:x1 - x, None]
        img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1 - sa) + rgb[y0 - y:y1 - y, x0 - x:x1 - x] * sa

    if order == "interleaved":
        for c, x, y in placed:
            blit(c, x, y, True)
            blit(c, x, y, False)
    else:
        for c, x, y in placed:
            blit(c, x, y, True)
        for c, x, y in placed:
            blit(c, x, y, False)
    return np.clip(np.rint(img), 0, 255).astype(np.uint8)


def encode(text: str, charmap: dict[str, int]) -> list[int]:
    """English text -> cells with font/charmap.tsv (no control words)."""
    try:
        return [charmap[ch] for ch in text]
    except KeyError as e:
        raise ValueError(f"no Latin glyph for {e.args[0]!r}") from None


def notation(words: list[int]) -> str:
    """Words -> textcodec notation for `build --text` (every cell as {G:hex})."""
    out, i = [], 0
    while i < len(words):
        c = words[i]
        if c == NEWLINE:
            out.append("{n}")
        elif c == PAGE:
            out.append(f"{{p:{words[i + 1]}}}")
            i += 1
        elif c >= 0x8000:
            from boku4.textcodec import control_name
            out.append(control_name(c))
        else:
            out.append(f"{{G:{c:03X}}}")
        i += 1
    return "".join(out)
