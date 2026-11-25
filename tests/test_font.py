"""Font atlas decoding and the committed glyph table (no disc needed)."""

import numpy as np

from boku4 import font


def _swizzle(lin: np.ndarray) -> bytes:
    """Inverse of font.unswizzle: (h, w_bytes) -> 16x8 blocks, row-major."""
    h, wb = lin.shape
    return lin.reshape(h // 8, 8, wb // 16, 16).transpose(0, 2, 1, 3).tobytes()


def test_pim2_4bpp_unswizzles_blocks_and_puts_low_nibble_left():
    # Catches: block order transposed, block size wrong, or nibble order flipped.
    # Each would scramble the glyph sheets (the S03 first decode looked like noise).
    w, h = 64, 16
    rng = np.random.default_rng(3)
    px = rng.integers(0, 16, (h, w), dtype=np.uint8)
    lin = (px[:, 0::2] | (px[:, 1::2] << 4)).astype(np.uint8)
    img = _swizzle(lin)
    pic = bytearray(0x30)
    pic[8:12] = len(img).to_bytes(4, "little")
    pic[12:14] = (0x30).to_bytes(2, "little")
    pic[0x13] = 4
    pic[0x14:0x16] = w.to_bytes(2, "little")
    pic[0x16:0x18] = h.to_bytes(2, "little")
    blob = b"PIM2" + bytes(12) + bytes(pic) + img
    assert np.array_equal(font.pim2_4bpp(blob), px)


def test_committed_glyph_table_covers_every_drawn_cell_once():
    # Catches: a hand edit that drops, duplicates or misnumbers a row. That would
    # shift decoding and encoding for every later glyph without any other error.
    table = font.load_table()
    assert sorted(table) == list(range(0x771))   # def_font 0x000-0x624, sysdata.bin[3] up to 0x770
    assert all(ch and conf in {"checked", "sure", "likely", "unsure"} for ch, conf in table.values())
    assert table[0][0] == chr(0x3000)
