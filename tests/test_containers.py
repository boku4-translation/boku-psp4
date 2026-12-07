"""Container writers on synthetic archives (no disc needed)."""

import io
import struct

from boku4 import dfi
from boku4.containers import BASE, Ofs3


def _ofs3(children: list[bytes], gap_names: bytes, tail_names: bytes, name_offs: list[int]) -> bytes:
    """Named OFS3 (type 3) with 16-aligned children; `gap_names` sits between child 0 and 1."""
    count = len(children)
    table = 4 + count * 12  # count field + entries, relative to BASE
    pos = -(-table // 16) * 16
    body = bytearray(pos)
    offs = []
    for i, c in enumerate(children):
        offs.append(pos)
        body += c
        body += bytes(-len(body) % 16)
        if i == 0:
            body += gap_names + bytes(-len(gap_names) % 16)
        pos = len(body)
    total = len(body)
    body += tail_names
    struct.pack_into("<I", body, 0, count)
    for i, c in enumerate(children):
        struct.pack_into("<III", body, 4 + i * 12, offs[i], len(c), name_offs[i])
    head = b"OFS3" + struct.pack("<IBBHI", 16, 3, 0, 16, total)
    return head + bytes(body)


def test_ofs3_splice_remaps_offsets_names_and_total():
    # Catches: a grown child overwriting a later child, name pointers in a gap
    # or after the data not following the shift, a stale `total`, or the
    # splice breaking the archive's 16-byte child alignment.
    kids = [b"A" * 20, b"B" * 33, b"C" * 7]
    gap = b"one\0"                     # lives between child 0 and child 1
    tail = b"two\0three\0"             # after the last child
    # name offsets are relative to BASE; compute where the strings landed
    probe = _ofs3(kids, gap, tail, [0, 0, 0])
    gap_at = probe.index(gap) - BASE
    tail_at = probe.index(tail) - BASE
    raw = _ofs3(kids, gap, tail, [gap_at, tail_at, tail_at + 4])
    arc = Ofs3(raw)
    assert [arc.name(i) for i in range(3)] == ["one", "two", "three"]
    assert arc.rewrite({}) == raw and arc.rewrite({1: kids[1]}) == raw  # no-op edits

    grown = b"X" * 100
    new = Ofs3(arc.rewrite({0: grown}))
    assert new.child(0) == grown
    assert [new.child(i) for i in (1, 2)] == kids[1:]
    assert [new.name(i) for i in range(3)] == ["one", "two", "three"]
    assert all(e.offset % 16 == 0 for e in new.entries)
    assert new.total - arc.total == new.entries[1].offset - arc.entries[1].offset > 0


def test_ofs3_fill_appends_empty_entries_without_moving_children():
    # Catches: filling an empty entry (D-030, the free drawings' captions) moving or overwriting another child,
    # a stale `total`, a misaligned new child, or a fill combined with a grown child losing either edit.
    kids = [b"A" * 20, b"", b"C" * 7]
    body = bytearray(32)                       # count + 3 entries of 8 bytes, padded to 16
    offs = []
    for c in kids:
        offs.append(len(body) if c else 0)
        body += c + bytes(-len(c) % 16)
    struct.pack_into("<I", body, 0, 3)
    for i, c in enumerate(kids):
        struct.pack_into("<II", body, 4 + i * 8, offs[i], len(c))
    arc = Ofs3(b"OFS3" + struct.pack("<IBBHI", 16, 0, 0, 16, len(body)) + bytes(body))

    new = Ofs3(arc.rewrite({1: b"filled"}))
    assert [new.child(i) for i in range(3)] == [kids[0], b"filled", kids[2]]
    assert [new.entries[i].offset for i in (0, 2)] == [arc.entries[i].offset for i in (0, 2)]
    assert new.entries[1].offset % 16 == 0 and len(new.raw) == BASE + new.total

    both = Ofs3(arc.rewrite({0: b"X" * 40, 1: b"filled"}))
    assert [both.child(i) for i in range(3)] == [b"X" * 40, b"filled", kids[2]]


def _dfi(entries: list[tuple[int, int, str, int, int]]) -> bytes:
    """Index bytes from (is_dir, link, name, sector, size) entries, root first."""
    names = b""
    rel = []
    for is_dir, link, name, sector, size in entries:
        rel.append(len(names))
        names += name.encode() + b"\0"
    n = len(entries)
    out = b"DFI\0" + struct.pack("<I", 0x200) + bytes(8)
    for i, (is_dir, link, _, sector, size) in enumerate(entries):
        to_names = (n - i) * dfi.ENTRY.size  # from this entry to the string area
        out += dfi.ENTRY.pack(is_dir, link, to_names + rel[i], sector, size)
    return out + names


def test_dfi_nested_dirs_and_pack():
    # Catches: reading a dir's link as a child count instead of its subtree size
    # (the part-1 bug), and pack() placing files off the 16-sector grid.
    idx = dfi.DfiIndex(_dfi([
        (1, 0, "", 0, 0),        # root
        (1, 4, "a", 0, 0),       # a/ spans a, b, x, y -> next sibling 4 entries on
        (1, 2, "b", 0, 0),       # a/b/ spans b, x
        (0, 0, "x", 0, 5),       # last child of b
        (0, 0, "y", 0, 3000),    # last child of a
        (0, 0, "z", 0, 1),       # last child of root
    ]))
    assert [f.path for f in idx.files] == ["a/b/x", "a/y", "z"]

    content = {"a/b/x": b"x" * 5, "a/y": b"y" * 3000, "z": b"z"}
    img = io.BytesIO()
    dfi.pack(idx, img, lambda f: content[f.path])
    again = dfi.DfiIndex(idx.to_bytes())
    assert [(f.sector, f.size) for f in again.files] == [(0, 5), (16, 3000), (32, 1)]
    for f in again.files:
        assert dfi.read_member(img, f) == content[f.path]
    assert len(img.getvalue()) == 48 * dfi.SECTOR


def test_cso_round_trip_stores_incompressible_blocks_and_is_deterministic(tmp_path):
    # Catches: a CSO whose index points one block off, a random (incompressible) block written as a
    # deflate stream PPSSPP cannot read, or two patcher runs giving different files.
    import os

    from boku4 import cso

    iso = tmp_path / "t.iso"
    iso.write_bytes(bytes(2048 * 3) + os.urandom(2048) + b"boku" * 1024)
    a, b = tmp_path / "a.cso", tmp_path / "b.cso"
    cso.write(iso, a, jobs=1, log=lambda *_: None)
    cso.write(iso, b, jobs=1, log=lambda *_: None)
    assert cso.read(a) == iso.read_bytes() and a.read_bytes() == b.read_bytes()
    index = __import__("struct").unpack_from("<6I", a.read_bytes(), cso.HEADER)
    assert index[3] & cso.PLAIN and not index[0] & cso.PLAIN and a.stat().st_size < iso.stat().st_size


def test_patcher_missing_iso_is_a_friendly_exit_and_default_output(tmp_path):
    # Catches: a missing ISO crashing patcher.run with a FileNotFoundError traceback (a dialog in the windowed
    # exe), and the GUI/CLI default output path not following the format.
    import pytest

    from boku4 import patcher

    with pytest.raises(SystemExit, match="ISO not found"):
        patcher.run(tmp_path / "nope.iso", tmp_path / "o.iso", payload=tmp_path)
    assert patcher.default_output(tmp_path / "Game.iso", "en", "cso") == tmp_path / "Game-en.cso"
