"""System text (S08) on synthetic files: no disc, no Japanese."""

import struct

import pytest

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
