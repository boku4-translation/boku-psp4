"""PIM2 / TIM2 textures: the codec (research/textures.md).

One picture per file. The pixels are palette indices (4 or 8 bpp), swizzled on PIM2 unless the picture says
otherwise; the palettes are 32-bit RGBA. UI atlases carry a BUV table in the picture header (map atlases and
the fish dish cards a BUW table, the same records 2 bytes longer): one rectangle per sprite with the palette
it draws with. `encode` writes indices and palettes back over the original file,
so an unchanged picture gives the same bytes.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

import numpy as np

PIC = 0x10                # picture header, after the file header
BUV_AT = 0x40
SPRITE_TABLES = {b"BUV\x00": 12, b"BUW\x00": 14}     # tag -> record size; BUW's 2 extra bytes are kept as they are
PSM_BPP = {4: 4, 5: 8}


@dataclass(frozen=True)
class Sprite:
    x: int
    y: int
    w: int
    h: int
    csa: int              # CLUT start in units of 16 colours
    psm: int              # GE pixel format: 4 = 4 bpp, 5 = 8 bpp
    cpsm: int             # GE CLUT format: 3 = 8888


def unpack5551(v: np.ndarray) -> np.ndarray:
    """16-bit CLUT entries (R in the low 5 bits, then G, B, and A in bit 15) as (n, 4) RGBA8."""
    v = v.astype(np.uint16)
    c = np.stack([v & 31, v >> 5 & 31, v >> 10 & 31], 1).astype(np.uint8)
    return np.concatenate([c << 3 | c >> 2, np.where(v >> 15, 255, 0).astype(np.uint8)[:, None]], 1)


def pack5551(c: np.ndarray) -> np.ndarray:
    """(n, 4) RGBA8 as 16-bit CLUT entries; exact for colours `unpack5551` made."""
    c = c.astype(np.uint16)
    return ((c[:, 0] >> 3) | (c[:, 1] >> 3) << 5 | (c[:, 2] >> 3) << 10 | (c[:, 3] >= 128) << 15).astype("<u2")


def swizzle(lin: np.ndarray) -> bytes:
    h, wb = lin.shape
    out = []
    for y in range(0, h, 8):            # a height that is no multiple of 8 ends in shorter blocks
        rows = lin[y:y + 8]
        out.append(rows.reshape(len(rows), wb // 16, 16).transpose(1, 0, 2).tobytes())
    return b"".join(out)


def unswizzle(raw: bytes, wb: int, h: int) -> np.ndarray:
    a = np.frombuffer(raw, np.uint8)
    out = np.empty((h, wb), np.uint8)
    for y in range(0, h, 8):
        n = min(8, h - y)
        out[y:y + n] = a[y * wb:(y + n) * wb].reshape(wb // 16, n, 16).transpose(1, 0, 2).reshape(n, wb)
    return out


class Picture:
    def __init__(self, raw: bytes):
        if raw[:4] not in (b"PIM2", b"TIM2"):
            raise ValueError("not a PIM2/TIM2")
        self.raw = bytes(raw)
        n = struct.unpack_from("<H", raw, 6)[0]
        if n != 1:
            raise ValueError(f"{n} pictures in one file: not supported")
        (self.total, self.clut_size, self.img_size, self.hdr_size, self.colours, self.fmt, self.mips,
         self.clut_type, self.img_type, self.w, self.h) = struct.unpack_from("<IIIHHBBBBHH", raw, PIC)
        if self.img_type not in (4, 5) or self.mips > 1:   # 0 = 1 level
            raise ValueError(f"image type {self.img_type}, {self.mips} mip levels: not supported")
        if self.clut_type & 0x7F not in (1, 3):
            raise ValueError(f"CLUT type {self.clut_type:#x}: not 16 or 32-bit")
        self.clut_bytes = 2 if self.clut_type & 0x7F == 1 else 4
        self.bpp = 4 if self.img_type == 4 else 8
        self.stride = self.w * self.bpp // 8
        self.img_at = PIC + self.hdr_size
        self.clut_at = self.img_at + self.img_size
        if self.stride * self.h != self.img_size:
            raise ValueError(f"{self.w}x{self.h} at {self.bpp} bpp is {self.stride * self.h} bytes, not {self.img_size}")
        # PIM2 (the PSP variant) is swizzled; TIM2 (the diary images) is linear
        self.swizzled = raw[:4] == b"PIM2" and self.stride % 16 == 0
        self.sprites = self._buv()
        data = raw[self.img_at:self.clut_at]
        lin = (unswizzle(data, self.stride, self.h) if self.swizzled
               else np.frombuffer(data, np.uint8).reshape(self.h, self.stride))
        self.index = (np.stack([lin & 15, lin >> 4], 2).reshape(self.h, self.w) if self.bpp == 4 else lin.copy())
        if self.clut_bytes == 2:
            self.clut = unpack5551(np.frombuffer(raw, "<u2", self.colours, self.clut_at))
        else:
            self.clut = np.frombuffer(raw, np.uint8, self.colours * 4, self.clut_at).reshape(-1, 4).copy()

    def representable(self, colours: np.ndarray) -> np.ndarray:
        """RGBA8 colours as the CLUT will store them (16-bit CLUTs round to 5551)."""
        return unpack5551(pack5551(colours)) if self.clut_bytes == 2 else colours

    @property
    def sprite_stride(self) -> int:
        """Bytes per sprite record: 12 for a BUV table, 14 for BUW, 0 when there is no table."""
        if self.hdr_size <= BUV_AT - PIC:
            return 0
        return SPRITE_TABLES.get(self.raw[BUV_AT:BUV_AT + 4], 0)

    def _buv(self) -> list[Sprite]:
        if not (k := self.sprite_stride):
            return []
        n = struct.unpack_from("<I", self.raw, BUV_AT + 4)[0]
        return [Sprite(*struct.unpack_from("<HHHHHBB", self.raw, BUV_AT + 8 + k * i)) for i in range(n)]

    @property
    def palette_size(self) -> int:
        return 16 if self.bpp == 4 else 256

    @property
    def palettes(self) -> int:
        return max(1, self.colours // self.palette_size)

    def clut_order(self, p: int) -> np.ndarray:
        """CLUT rows of palette p in index order. 8 bpp TIM2 CSM1 palettes (clut type without 0x80)
        store colours 8-15 and 16-23 of every 32 swapped; PIM2 palettes are straight."""
        n = min(self.palette_size, self.colours)
        idx = np.arange(n)
        if self.raw[:4] == b"TIM2" and self.bpp == 8 and not self.clut_type & 0x80:
            idx = (idx & ~0x18) | ((idx & 8) << 1) | ((idx & 16) >> 1)
        return p * self.palette_size + idx

    def palette(self, p: int) -> np.ndarray:
        """(n, 4) RGBA8 as stored (PIM2 alpha is 0-255, TIM2 alpha 0-128)."""
        return self.clut[self.clut_order(p)]

    def rgba(self, p: int = 0, index: np.ndarray | None = None) -> np.ndarray:
        """Decoded (h, w, 4) with palette p; indices past the palette decode as transparent."""
        pal = np.zeros((256, 4), np.uint8)
        src = self.palette(p).astype(int)
        if self.raw[:4] == b"TIM2":
            src[:, 3] = np.minimum(src[:, 3] * 255 // 128, 255)
        pal[:len(src)] = src
        return pal[self.index if index is None else index]

    def sprite_palette(self, s: Sprite) -> int:
        return s.csa * 16 // self.palette_size

    def encode(self, index: np.ndarray, clut: np.ndarray | None = None,
               sprites: list[Sprite] | None = None, tall: bool = False) -> bytes:
        """The file with new indices, palettes and sprite table. A taller or wider index array grows the picture;
        a new width is a power of two. The game takes the size from the header (seen in PPSSPP, S12)."""
        h, w = index.shape
        if w < self.w or h < self.h or w != self.w and w & (w - 1):
            raise ValueError(f"cannot change the picture from {self.w}x{self.h} to {w}x{h}")
        if (w, h) != (self.w, self.h) and max(w, h // 2 if tall else h) > 512:      # the GE's largest texture
            raise ValueError(f"{w}x{h} is past 512")
        idx = index.astype(np.uint8)
        lin = (idx[:, 0::2] | idx[:, 1::2] << 4) if self.bpp == 4 else idx
        data = swizzle(lin) if self.swizzled else lin.tobytes()
        c = (self.clut if clut is None else clut).astype(np.uint8)
        clut_raw = pack5551(c).tobytes() if self.clut_bytes == 2 else c.tobytes()
        head = bytearray(self.raw[:self.img_at])
        grow = len(data) - self.img_size
        if grow:
            struct.pack_into("<I", head, PIC, self.total + grow)
            struct.pack_into("<I", head, PIC + 8, len(data))
            struct.pack_into("<HH", head, PIC + 0x14, w, h)
        for i, s in enumerate(sprites or []):
            struct.pack_into("<HHHHHBB", head, BUV_AT + 8 + self.sprite_stride * i, s.x, s.y, s.w, s.h, s.csa, s.psm,
                             s.cpsm)
        return bytes(head) + data + clut_raw + self.raw[self.clut_at + len(clut_raw):]


def fold(raw: bytes) -> bytes:
    """A 4 bpp PIM2 of up to twice the GE's height (one palette) as an 8 bpp one: the upper half in the low nibble
    of each pixel, the lower half in the high nibble, and one 256-colour palette per half that looks at its nibble
    only. The game takes the picture's format from the GsTex0 word and each sprite's palette from the BUV table."""
    p = Picture(raw)
    half = p.h // 2
    if p.bpp != 4 or p.palettes != 1 or not p.swizzled or p.h % 16 or not p.sprites or p.clut_bytes != 4:
        raise ValueError("only a swizzled 4 bpp picture with one palette and a sprite table can be folded")
    data = swizzle(p.index[:half] | p.index[half:] << 4)
    i = np.arange(256)
    clut = np.concatenate([p.clut[i & 15], p.clut[i >> 4]]).astype(np.uint8).tobytes()
    head = bytearray(raw[:p.img_at])
    struct.pack_into("<IIIHH", head, PIC, p.hdr_size + len(data) + len(clut), len(clut), len(data), p.hdr_size, 512)
    head[PIC + 0x12] |= 0x80               # the CLUT type of the 8 bpp PIM2s on the disc
    head[PIC + 0x13] = 5
    struct.pack_into("<HH", head, PIC + 0x14, p.w, half)
    tex0 = struct.unpack_from("<I", head, PIC + 0x18)[0]       # the game takes the format from here: PSMT4 -> PSMT8
    struct.pack_into("<I", head, PIC + 0x18, tex0 & ~0x3F00000 | 0x1300000)
    for k, s in enumerate(p.sprites):
        low = s.y < half
        if low and s.y + s.h > half:
            raise ValueError(f"sprite {k} lies across the fold")
        struct.pack_into("<HHHHHBB", head, BUV_AT + 8 + p.sprite_stride * k, s.x, s.y if low else s.y - half, s.w, s.h,
                         0 if low else 16, 5, s.cpsm)
    out = bytes(head) + data + clut
    q = Picture(out)
    for s, t in zip(p.sprites, q.sprites):
        a = p.rgba(0, p.index[s.y:s.y + s.h, s.x:s.x + s.w])
        if (a != q.rgba(q.sprite_palette(t), q.index[t.y:t.y + t.h, t.x:t.x + t.w])).any():
            raise ValueError("the folded picture looks different")
    return out
