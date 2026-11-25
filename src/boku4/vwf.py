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
        elif c in (COLOUR_ON, COLOUR_OFF) or c >= 0x8000:
            pass
        else:
            if not w.blank(c):
                out[-1].append((c, x, y))
            x += w.advance(c, box.fixed_advance)
        i += 1
    return out


def measure(cells: list[int], w: Widths, box: Box) -> int:
    """Pen advance of a run of cells (no control words)."""
    return sum(w.advance(c, box.fixed_advance) for c in cells)


def wrap(cells: list[int], space: int, w: Widths, box: Box, page_param: int = 0) -> list[int]:
    """Greedy word wrap of a control-free run of cells into rows and pages.

    Breaks only at `space` cells (dropped at a break). A word wider than a row is
    split by cell. Returns words ready to store (without the 0x8000 end).
    `page_param` is the word after each 0x8002 (its meaning is open: S07).
    """
    rows: list[list[int]] = [[]]
    word: list[int] = []

    def place(wd: list[int]) -> None:
        row = rows[-1]
        lead = [space] if row else []
        if measure(row + lead + wd, w, box) <= box.max_width:
            row.extend(lead + wd)
            return
        if row:
            rows.append([])
        for c in wd:
            if rows[-1] and measure(rows[-1] + [c], w, box) > box.max_width:
                rows.append([])
            rows[-1].append(c)

    for c in cells:
        if c == space:
            if word:
                place(word)
            word = []
        else:
            word.append(c)
    if word:
        place(word)
    out: list[int] = []
    for k, row in enumerate(rows):
        if k:
            out += [PAGE, page_param] if k % box.lines_per_page == 0 else [NEWLINE]
        out += row
    return out


def render(placed: list[tuple[int, int, int]], atlas, screen=(272, 480), shadow: int = 0):
    """Alpha image of one page: our mirror of the game's glyph sprites (numpy, 0..15 ink).

    `atlas` is a stacked font atlas (font.atlas layout). Returns (ink, shadow_ink) arrays;
    the shadow is the same glyphs one pixel down and right, as the engine draws them.
    """
    import numpy as np

    from boku4 import font

    ink = np.zeros(screen, np.uint8)
    sh = np.zeros(screen, np.uint8)
    for cell, x, y in placed:
        g = font.glyph(atlas, cell)
        for dst, dx in ((ink, 0), (sh, 1)):
            y0, x0 = y + dx, x + dx
            ys, xs = slice(max(y0, 0), min(y0 + 16, screen[0])), slice(max(x0, 0), min(x0 + 16, screen[1]))
            sub = g[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
            np.maximum(dst[ys, xs], sub, out=dst[ys, xs])
    return ink, sh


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
        else:
            out.append(f"{{G:{c:03X}}}")
        i += 1
    return "".join(out)
