from boku4 import vwf


def test_wrap_keeps_rows_within_width_and_pages_after_three_rows():
    # Catches: rows that overflow the box, or a page break placed after the wrong row
    # (the game never wraps by itself, so an overflowing row runs off the screen).
    table = bytearray(2048)
    table[0x100] = 7          # a letter, 7 px
    table[0x101] = 0x80 | 4   # space, blank, 4 px
    w = vwf.Widths(bytes(table))
    box = vwf.Box(x=16, y=196, line_pitch=18, max_width=100, lines_per_page=3, fixed_advance=18)
    words = ([0x100] * 5 + [0x101]) * 20          # 20 words of 35 px
    out = vwf.wrap(words, 0x101, w, box, page_param=7)
    placed = vwf.pages(out + [vwf.END], w, box)
    assert [len({y for _, _, y in p}) for p in placed] == [3, 3, 3, 1]   # 2 words per row, 10 rows
    for page in placed:
        assert {y for _, _, y in page} <= {196, 214, 232}
        assert all(x + 7 - 16 <= 100 for _, x, _ in page)
    assert out[out.index(vwf.PAGE) + 1] == 7
