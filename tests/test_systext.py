"""System text (S08) on synthetic files: no disc, no Japanese."""

import struct

import pytest

from boku4 import ebtext as E
from boku4 import systext as T


def _ofs3(children: list[bytes]) -> bytes:
    pos = -(-(4 + 8 * len(children)) // 16) * 16
    body, ents = bytearray(pos), []
    for c in children:
        ents.append((pos, len(c)))
        body += c + bytes(-len(c) % 16)
        pos = len(body)
    struct.pack_into("<I", body, 0, len(children))
    for i, e in enumerate(ents):
        struct.pack_into("<II", body, 4 + 8 * i, *e)
    return b"OFS3" + struct.pack("<IBBHI", 16, 0, 0, 16, len(body)) + bytes(body)


def _w(*w: int) -> bytes:
    return struct.pack(f"<{len(w)}H", *w)


def test_line_list_patch_keeps_item_count_and_untouched_bytes(monkeypatch):
    # Catches: a list item replaced by words holding 0x8001/0x8000 (the game looks items up by
    # position, so the count must not change); a null patch altering bytes; a patch spilling past its item.
    s = T.Surface("TST", "t.bin", (T.Part((), (1,), "L"),), "test")
    monkeypatch.setitem(T.BY_CODE, "TST", s)
    lst = _w(5, 6, 0x8001, 7, 0x8001, 8, 9, 10, 0x8001, 0x8000, 0)      # three items, closing 0x8001 0x8000, pad
    raw = _ofs3([b"x" * 40, lst, b"tail" * 4])
    assert [w for _, w in T.file_texts(s, "t.bin", raw)] == [[5, 6], [7], [8, 9, 10]]
    same = {T.text_id("TST", 1, k): w for k, (_, w) in enumerate(T.file_texts(s, "t.bin", raw))}
    assert T.patch_file("t.bin", raw, same) == raw
    out = T.patch_file("t.bin", raw, {"TST:001:001": [1, 2, 3, 4, 5, 6, 7]})
    assert [w for _, w in T.file_texts(s, "t.bin", out)] == [[5, 6], [1, 2, 3, 4, 5, 6, 7], [8, 9, 10]]
    assert T.archive(out, ()).child(0) == b"x" * 40 and T.archive(out, ()).child(2) == b"tail" * 4
    for bad in ([1, T.NEWLINE, 2], [T.END]):
        with pytest.raises(ValueError):
            T.patch_file("t.bin", raw, {"TST:001:001": bad})


def test_map_menu_list_is_written_to_every_mirror_map(monkeypatch):
    # Catches (S11): a map menu list (child 10) translated only in its source map, so the shop in the
    # other ten maps (or fishing in 42 of 43) stays Japanese; or a mirror's other children disturbed.
    s = T._maplist("TST", "B90000", 1, ("B90001", "C90000"), "test")
    monkeypatch.setitem(T.BY_CODE, "TST", s)
    menu = _ofs3([b"layout" * 4, _w(5, 6, 0x8001, 7, 0x8001)])
    raw = _ofs3([b"head" * 4] + [b""] * 9 + [menu])
    out = {}
    for rel in ("map_gz/M_B90000.bin.gz", "map_gz/M_B90001.bin.gz", "map_gz/M_C90000.bin.gz"):
        out[rel] = T.patch_file(rel, raw, {"TST:001:001": [9, 9]})
        assert [w for _, w in T.file_texts(s, rel, out[rel])] == [[5, 6], [9, 9]]
        assert T.archive(out[rel], ()).child(0) == b"head" * 4
        assert T.archive(out[rel], (10,)).child(0) == b"layout" * 4
    assert T.patch_file("map_gz/M_B90002.bin.gz", raw, {"TST:001:001": [9, 9]}) == raw


def test_aq_footer_size_and_padding_follow_the_block():
    # Catches: a longer quiz block that leaves the footer's size stale (or its 16-byte padding wrong),
    # moves the block start, or changes a file when nothing was replaced.
    audio = b"SGXD" + bytes(60)
    blk = _w(1, 2, T.NEWLINE, 3, T.END, 4, T.END)
    def make(b: bytes) -> bytes:
        pad = bytes(-len(b) % 16)
        return audio + b + pad + struct.pack("<3I", len(audio), len(audio), len(b)) + T.FOOTER
    raw = make(blk)
    assert T.aq_splice(raw, {}) == raw
    out = T.aq_splice(raw, {1: [9] * 12})
    assert out == make(_w(1, 2, T.NEWLINE) + _w(*[9] * 12) + _w(T.END, 4, T.END)) and len(out) % 16 == 0
    assert T.aq_splice(out, {1: [3]}) == make(_w(1, 2, T.NEWLINE, 3, T.END, 4, T.END))


def test_aq_answer_index_is_no_text_and_survives_a_patch():
    # Catches (S08 part 11): the block's last item, one cell 0-2 that the quiz stores as the right
    # answer (script variable 0xBF), offered as a text and "translated" to a comma, which changed the cell.
    s = T.BY_CODE["AQ"]
    audio = b"SGXD" + bytes(12)
    blk = _w(5, T.NEWLINE, 6, T.END, 7, 8, T.NEWLINE, 9, T.END, 2, T.END)   # rows, a line with a 0x8001, index 2
    raw = audio + blk + bytes(-len(blk) % 16) + struct.pack("<3I", len(audio), len(audio), len(blk)) + T.FOOTER
    ids = [i for i, _ in T.file_texts(s, "sound/aq/AQ07.sgd", raw)]
    assert ids == ["AQ:007:000", "AQ:007:001", "AQ:007:002", "AQ:007:003"]
    out = T.patch_file("sound/aq/AQ07.sgd", raw, {"AQ:007:003": [1] * 9})
    assert T.aq_items(out) == [[5, T.NEWLINE, 6], [7, 8, T.NEWLINE] + [1] * 9, [2]]


def test_ebtext_lint_rejects_overlong_text_and_reordered_format_specifiers():
    # Catches: an English save-dialog string longer than the bytes up to the next EBOOT string (it would overwrite
    # its neighbour), or %d/%s in another order than the Japanese (the game passes the arguments by position).
    it = E.Item("EBOT:000:001", 0x1000, "utf8", 12)
    assert E.check_row(it, "%d)%s x", "%d) %s b", None) == []
    assert any("budget 12" in m for m in E.check_row(it, "%d)%s x", "%d) %s 123456", None))
    assert any("differ" in m for m in E.check_row(it, "%d)%s x", "%s %d", None))
    yn = E.Item("EBOT:002:000", 0x2000, "glyph", 7)
    assert E.check_row(yn, "", "Yes{n}No", [1, 2, 3, 0x8001, 4, 5]) == []
    assert E.check_row(yn, "", "Yes No", [1, 2, 3, 0, 4, 5]) != []


def test_ebtext_pads_to_the_next_string_and_moved_strings_go_to_the_translation_area():
    # Catches: a shorter English string leaving the rest of the Japanese string after our NUL, and a budget
    # that ignores the NUL padding up to the next string's start.
    lo = 0x1000
    mem = bytes([0xE3, 0x81, 0x82]) * 4 + bytes(3) + b"next" + bytes(9)
    img = (mem, lo, lo + len(mem))
    assert E.budget_at(img, lo) == 14                         # 12 text bytes + 3 NULs - 1
    it = E.Item("EBOT:001:000", lo, "utf8", 14)
    (addr, unit, data), = E.patches({it.id: it}, {it.id: "Ab{n}c"}, lambda t: [])
    assert (addr, unit, data) == (lo, "byte", b"Ab\nc" + bytes(11))
    with pytest.raises(ValueError):
        E.patches({it.id: it}, {it.id: "x" * 15}, lambda t: [])
    # Catches: a moved string (the beetle names) written over the Japanese bytes instead of free space,
    # or its pointer word left pointing at the Japanese.
    mv = E.Item("EBOT:001:001", lo, "utf8", 39, 0x2000)
    (pa, unit, data), = E.patches({mv.id: mv}, {mv.id: "Rhinoceros Beetle"}, lambda t: [])
    assert (pa, unit, data) == (0x2000, "moved", b"Rhinoceros Beetle\0")
    from boku4 import tldata

    area = 0x3000
    w = dict(tldata.writes(tldata.TlData(moved=[(pa, data)], vox=b"V" * 5), area, area + 0x40))
    assert w[area + tldata.HEADER] == b"Rhinoceros Beetle\0" and w[0x2000] == (area + 8).to_bytes(4, "little")
    assert w[area] == bytes(4) + (area + 28).to_bytes(4, "little") and lo not in w   # no movie pack; voice at +28
    # Catches: translation data running past the free space into whatever follows it.
    with pytest.raises(ValueError, match="overflow"):
        tldata.writes(tldata.TlData(vox=b"V" * 0x40), area, area + 0x40)
