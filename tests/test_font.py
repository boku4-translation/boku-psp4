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


def test_latin_inject_roundtrips_swizzle_and_touches_only_our_cells():
    # Catches: a swizzle that is not the inverse of font.unswizzle, a null inject that changes bytes,
    # an inject that damages pixels outside our cells and their facing border columns, or a border
    # texel left inked (the thin bar after line ends in scaled/upscaled text, S08).
    import pytest

    from boku4 import config, latinfont

    rng = np.random.default_rng(5)
    lin = rng.integers(0, 256, (64, 64), dtype=np.uint8)
    assert np.array_equal(font.unswizzle(latinfont.swizzle(lin), 64, 64), lin)

    path = config.DISC / "cdimg/system/sysdata.bin"
    if not path.is_file():
        pytest.skip("disc/ not imported")
    from boku4.containers import Ofs3

    outer = Ofs3(path.read_bytes())
    child = outer.child(3)
    glyphs = latinfont.load_glyphs()
    assert latinfont.inject(child, {}, {}) == child
    cm = {"A": 0x7F0, "z": 0x034}
    new = latinfont.inject(child, glyphs, cm)
    before = font.pim2_4bpp(Ofs3(child).child(0)), font.pim2_4bpp(Ofs3(child).child(1))
    after = font.pim2_4bpp(Ofs3(new).child(0)), font.pim2_4bpp(Ofs3(new).child(1))
    mask = [np.zeros((512, 512), bool) for _ in range(2)]
    for cell in cm.values():
        page, i = divmod(cell, font.PER_PAGE)
        r, c = divmod(i, font.PER_ROW)
        mask[page][r * 16:r * 16 + 16, c * 16:c * 16 + 16] = True
        mask[page][r * 16:r * 16 + 16, c * 16 + 16] = True        # column 0 of the cell after
        if c:
            mask[page][r * 16:r * 16 + 16, c * 16 - 1] = True    # column 15 of the cell before
        if r < font.PER_ROW - 1:
            mask[page][r * 16 + 16, c * 16:c * 16 + 16] = True    # row 0 of the cell below
        if r:
            mask[page][r * 16 - 1, c * 16:c * 16 + 16] = True    # row 15 of the cell above
    for p in range(2):
        assert np.array_equal(before[p][~mask[p]], after[p][~mask[p]])
    at = np.concatenate(after, 0)
    assert np.array_equal(font.glyph(at, 0x7F0), latinfont.placed(glyphs["A"][0]))
    for cell in cm.values():
        assert not font.glyph(at, cell)[:, [0, 15]].any()
        assert not font.glyph(at, cell + 1)[:, 0].any() and not font.glyph(at, cell - 1)[:, 15].any()
        assert cell + 32 >= 2048 or not font.glyph(at, cell + 32)[0].any()
        assert not font.glyph(at, cell - 32)[15].any()


def test_committed_latin_charmap_is_collision_free_and_in_allowed_cells():
    # Catches: two characters on one cell, a Latin glyph on kana/punctuation cells (< 0x117) or on the
    # multi-cell words 0x5C2-0x5D6, or a charmap that no longer covers the charset.
    import pytest

    from boku4 import latinfont

    cm = latinfont.load_charmap()
    latinfont.validate_charmap(cm)
    bad = dict(cm)
    bad["a"] = bad["b"]
    with pytest.raises(ValueError):
        latinfont.validate_charmap(bad)
    bad = dict(cm)
    bad["%"] = 0x5C5
    with pytest.raises(ValueError):
        latinfont.validate_charmap(bad)
    latinfont.load_glyphs()   # latin.txt + compose.tsv cover the whole charset


def test_dialogue_glyph_keeps_one_pixel_gaps_and_outlines_in_black():
    # Catches: bold closing a 1 px gap (the two dots of a diaeresis merged into a bar, S06),
    # an outline texel that lands on a white palette entry, or a palette that changes alpha 0.
    from boku4 import latinfont

    ramp = np.array([[255, 255, 255, a] for a in np.linspace(0, 255, 16).astype(int)], np.uint8)
    new, remap = latinfont.dialogue_palette(ramp)
    assert new[0, 3] == 0 and remap[0] == 0 and remap[15] == latinfont.WHITE_STEPS
    assert (new[latinfont.WHITE_STEPS + 1:, :3] == 0).all()
    ink = np.zeros((16, 16), np.uint8)
    ink[4, 0] = ink[4, 2] = 15                 # two dots, 1 px apart, the first on column 0
    cell, adv = latinfont.outlined((ink, 6), ramp[:, 3], new)
    assert adv == 6 + latinfont.DIALOGUE_ADVANCE
    row = cell[4]
    white = (row >= 1) & (row <= latinfont.WHITE_STEPS)
    assert white[2] and white[4] and not white[3]   # shifted 2 px right, gap still open
    assert row[3] == latinfont.BLACK               # and the gap is outline
    assert not cell[:, 0].any()                    # outline clear of the cell border


def test_plain_twins_cover_ascii_off_charmap_cells_and_smoothing_keeps_corners_square():
    # Catches: a twin on a cell the charmap already uses, printable ASCII without a plain twin (dark menu
    # text would fall back to the bold outlined blob, S08 part 7), smoothing that rounds an L's inner
    # corner or leaves a diagonal step hard, or a twinned Widths that measures the bold cell.
    from boku4 import latinfont, vwf

    cm, tw = latinfont.load_charmap(), latinfont.load_charmap(latinfont.TWINS)
    glyphs = latinfont.load_glyphs()
    assert not set(cm.values()) & set(tw.values()) and len(set(tw.values())) == len(tw)
    assert {ch for ch in cm if ord(ch) < 0x7F and glyphs[ch][0].any()} <= set(tw)
    # Catches: a twin under one whose descender reaches the shared cell edge (a red dash over "p", S12)
    at = {c: ch for ch, c in tw.items()}
    for c, ch in at.items():
        up = at.get(c - 32)
        assert not (up and (glyphs[up][0][15].any() or glyphs[ch][0][0].any())), (up, ch)
    a = np.zeros((16, 16), int)
    a[2, 2] = a[3, 3] = 255                        # a diagonal step
    a[8, 2] = a[9, 2] = a[9, 3] = 255              # an L: inner corner at (8, 3)
    s = latinfont.smoothed(a)
    assert 0 < s[2, 3] < 255 and 0 < s[3, 2] < 255 and s[8, 3] == 0
    table = bytearray(2048)
    table[0x40], table[0x700] = 9, 6
    assert vwf.Widths(bytes(table)).twinned({0x40: 0x700}).advance(0x40, 16) == 6
