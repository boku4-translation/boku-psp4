"""The game font `/font/def_font.bin` and the glyph table (research/glyphs.md).

def_font.bin is an OFS3 with two PIM2 children. Each is a 512x512 4bpp
swizzled texture with a 16-entry CLUT (ink level = index, 0 = background).
Glyph cells are 16x16 in row-major order, 32 per row, so page p holds glyph
indices p*1024 .. p*1024+1023. Text stores these indices as u16 values.

Sheets rendered here contain the game's pixels: they go to work/ only.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from boku4 import config
from boku4.containers import Ofs3

CELL = 16
PER_ROW = 32
PER_PAGE = PER_ROW * PER_ROW
FONT_PATH = Path("cdimg/font/def_font.bin")
TABLE = config.ASSETS / "translation" / "glyphs.tsv"


def load_table(path: Path = TABLE) -> dict[int, tuple[str, str]]:
    """glyphs.tsv -> {index: (char, conf)}. `U+XXXX` cells become that code point."""
    out: dict[int, tuple[str, str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or line.startswith("index\t"):
            continue
        idx, ch, conf, *_ = line.split("\t")
        if ch.startswith("U+"):
            ch = chr(int(ch[2:], 16))
        i = int(idx, 16)
        if i in out:
            raise ValueError(f"{path.name}: index {idx} listed twice")
        out[i] = (ch, conf)
    return out


def unswizzle(raw: bytes, width_bytes: int, height: int) -> np.ndarray:
    """PSP swizzle: 16-byte x 8-row blocks stored contiguously, row-major."""
    a = np.frombuffer(raw, np.uint8)[: width_bytes * height]
    return a.reshape(height // 8, width_bytes // 16, 8, 16).transpose(0, 2, 1, 3).reshape(height, width_bytes)


def pim2_4bpp(b: bytes) -> np.ndarray:
    """Decode a single-picture PIM2 holding a swizzled 4bpp image; returns CLUT indices."""
    if b[:4] != b"PIM2":
        raise ValueError("not a PIM2")
    pic = 0x10
    img_size = int.from_bytes(b[pic + 8:pic + 12], "little")
    hdr_size = int.from_bytes(b[pic + 12:pic + 14], "little")
    image_type = b[pic + 0x13]
    w = int.from_bytes(b[pic + 0x14:pic + 0x16], "little")
    h = int.from_bytes(b[pic + 0x16:pic + 0x18], "little")
    if image_type != 4:
        raise ValueError(f"image type {image_type} is not 4bpp")
    start = pic + hdr_size
    lin = unswizzle(b[start:start + img_size], w // 2, h)
    return np.stack([lin & 15, lin >> 4], 2).reshape(h, w)


def atlas(disc: Path | None = None) -> np.ndarray:
    """All font pages stacked vertically: shape (pages*512, 512), values 0..15."""
    raw = ((disc or config.DISC) / FONT_PATH).read_bytes()
    o = Ofs3(raw)
    pages = [pim2_4bpp(o.child(i)) for i in range(len(o.entries)) if o.child(i)[:4] == b"PIM2"]
    return np.concatenate(pages, 0)


def glyph(at: np.ndarray, index: int) -> np.ndarray:
    page, i = divmod(index, PER_PAGE)
    r, c = divmod(i, PER_ROW)
    y = page * 512 + r * CELL
    return at[y:y + CELL, c * CELL:(c + 1) * CELL]


def count(at: np.ndarray) -> int:
    return (at.shape[0] // CELL) * PER_ROW


def is_blank(at: np.ndarray, index: int) -> bool:
    return not glyph(at, index).any()


# 3x5 hex digits for sheet labels (our own bitmap).
_DIGITS = {
    "0": "111101101101111", "1": "010110010010111", "2": "111001111100111", "3": "111001111001111",
    "4": "101101111001001", "5": "111100111001111", "6": "111100111101111", "7": "111001010010010",
    "8": "111101111101111", "9": "111101111001111", "A": "111101111101101", "B": "110101110101110",
    "C": "111100100100111", "D": "110101101101110", "E": "111100111100111", "F": "111100111100100",
}


def _draw_text(img: np.ndarray, x: int, y: int, text: str, scale: int) -> None:
    for k, ch in enumerate(text):
        bits = _DIGITS[ch]
        for j in range(15):
            if bits[j] == "1":
                r, c = divmod(j, 3)
                yy, xx = y + r * scale, x + (k * 4 + c) * scale
                img[yy:yy + scale, xx:xx + scale] = 0


def sheet(at: np.ndarray, first: int, n: int = 256, cols: int = 16, scale: int = 3) -> np.ndarray:
    """Grey image: glyphs first..first+n, each labeled with its hex index above it."""
    lab = 5 * 2 + 4
    cw, ch = CELL * scale + 8, CELL * scale + lab + 6
    rows = -(-n // cols)
    img = np.full((rows * ch, cols * cw), 255, np.uint8)
    for k in range(n):
        idx = first + k
        if idx >= count(at):
            break
        r, c = divmod(k, cols)
        x0, y0 = c * cw + 4, r * ch + 2
        _draw_text(img, x0, y0, f"{idx:03X}", 2)
        g = glyph(at, idx)
        tile = (255 - g.astype(np.int32) * 17).astype(np.uint8)
        tile = np.kron(tile, np.ones((scale, scale), np.uint8))
        gy = y0 + lab
        img[gy - 1, x0 - 1:x0 + CELL * scale + 1] = 180
        img[gy + CELL * scale, x0 - 1:x0 + CELL * scale + 1] = 180
        img[gy:gy + CELL * scale, x0 - 1] = 180
        img[gy:gy + CELL * scale, x0 + CELL * scale] = 180
        img[gy:gy + CELL * scale, x0:x0 + CELL * scale] = tile
    return img


def write_png(path: Path, grey: np.ndarray) -> None:
    from boku4.ppsspp import _png

    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [bytes(np.repeat(r, 3)) for r in grey]
    path.write_bytes(_png(grey.shape[1], grey.shape[0], rows))


def render_sheets(out_dir: Path, per_sheet: int = 256) -> list[Path]:
    at = atlas()
    paths = []
    for first in range(0, count(at), per_sheet):
        p = out_dir / f"font-{first:03X}.png"
        write_png(p, sheet(at, first, per_sheet))
        paths.append(p)
    return paths
