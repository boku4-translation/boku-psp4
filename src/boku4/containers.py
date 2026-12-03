"""Readers and writers for the game's container formats (see research/containers.md).

gzip  RFC 1952 member, FLG = FNAME only, OS = 11 (NTFS), no trailing data.
gzx   b"gzx\\0" + u32 uncompressed size + 8 zero bytes + one gzip member.
OFS3  archive: 16-byte header, entry table, child data, optional name strings.

Writers never touch bytes they don't have to: an OFS3 rewrite with no
replacements returns the input unchanged, and a replaced child is spliced in
with everything after it moved back by a multiple of the archive's alignment.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from math import gcd

# ---------------------------------------------------------------- gzip / gzx

GZ_MAGIC = b"\x1f\x8b"
GZX_MAGIC = b"gzx\x00"


@dataclass
class GzipMember:
    name: bytes | None   # FNAME field without the NUL
    mtime: int
    xfl: int
    os: int
    data: bytes          # decompressed payload


def parse_gzip(b: bytes) -> GzipMember:
    if b[:3] != b"\x1f\x8b\x08":
        raise ValueError("not a deflate gzip member")
    flg, mtime, xfl, os_ = b[3], *struct.unpack_from("<IBB", b, 4)
    if flg & ~0x08:
        raise ValueError(f"unsupported gzip flags {flg:#x}")
    pos, name = 10, None
    if flg & 0x08:
        end = b.index(0, pos)
        name, pos = b[pos:end], end + 1
    d = zlib.decompressobj(-15)
    data = d.decompress(b[pos:]) + d.flush()
    tail = d.unused_data
    if len(tail) != 8:
        raise ValueError(f"gzip member has {len(tail) - 8} bytes of trailing data")
    crc, isize = struct.unpack("<II", tail)
    if crc != zlib.crc32(data) or isize != len(data) & 0xFFFFFFFF:
        raise ValueError("gzip CRC or size mismatch")
    return GzipMember(name, mtime, xfl, os_, data)


def build_gzip(m: GzipMember, level: int = 9) -> bytes:
    flg = 0x08 if m.name is not None else 0
    head = GZ_MAGIC + struct.pack("<BBIBB", 8, flg, m.mtime, m.xfl, m.os)
    if m.name is not None:
        head += m.name + b"\x00"
    c = zlib.compressobj(level, zlib.DEFLATED, -15, 9)
    body = c.compress(m.data) + c.flush()
    return head + body + struct.pack("<II", zlib.crc32(m.data), len(m.data) & 0xFFFFFFFF)


def parse_gzx(b: bytes) -> GzipMember:
    if b[:4] != GZX_MAGIC:
        raise ValueError("not a gzx file")
    usize = struct.unpack_from("<I", b, 4)[0]
    m = parse_gzip(b[16:])
    if len(m.data) != usize:
        raise ValueError("gzx size field does not match the payload")
    return m


def build_gzx(m: GzipMember, level: int = 9) -> bytes:
    return GZX_MAGIC + struct.pack("<I", len(m.data)) + bytes(8) + build_gzip(m, level)


def kind(b: bytes) -> str:
    if b[:4] == GZX_MAGIC:
        return "gzx"
    if b[:2] == GZ_MAGIC:
        return "gzip"
    if b[:4] == OFS3_MAGIC:
        return "ofs3"
    return "raw"

# ---------------------------------------------------------------- OFS3

OFS3_MAGIC = b"OFS3"
BASE = 16  # entry offsets and name offsets are relative to the end of the header


@dataclass
class Ofs3Entry:
    offset: int        # relative to BASE
    size: int
    name_offset: int | None


class Ofs3:
    """OFS3 archive.

    Header: b"OFS3", u32 header size (16), u8 type, u8 0, u16 unknown (16/64/320),
            u32 total (end of data, relative), u32 count.
    Entries: (u32 offset, u32 size) or, when type & 2, (offset, size, name offset).
    """

    def __init__(self, raw: bytes):
        if raw[:4] != OFS3_MAGIC or struct.unpack_from("<I", raw, 4)[0] != 16:
            raise ValueError("not an OFS3 archive")
        self.raw = bytes(raw)
        self.type = raw[8]
        self.total, count = struct.unpack_from("<II", raw, 12)
        self.named = bool(self.type & 2)
        width = 12 if self.named else 8
        self.entries: list[Ofs3Entry] = []
        for i in range(count):
            vals = struct.unpack_from("<III" if self.named else "<II", raw, 20 + i * width)
            self.entries.append(Ofs3Entry(vals[0], vals[1], vals[2] if self.named else None))

    def child(self, i: int) -> bytes:
        e = self.entries[i]
        return self.raw[BASE + e.offset:BASE + e.offset + e.size]

    def name(self, i: int) -> str | None:
        e = self.entries[i]
        if e.name_offset is None:
            return None
        start = BASE + e.name_offset
        return self.raw[start:self.raw.index(0, start)].decode("ascii", "replace")

    @property
    def alignment(self) -> int:
        """Largest power of two (16..2048) dividing every child offset."""
        g = 0
        for e in self.entries:
            if e.size:
                g = gcd(g, e.offset)
        a = 16
        while a < 2048 and g % (a * 2) == 0 and g:
            a *= 2
        return a

    def rewrite(self, replacements: dict[int, bytes]) -> bytes:
        """Return the archive with children replaced ({entry index: new bytes})."""
        if not replacements:
            return self.raw
        fills = {i: d for i, d in replacements.items() if self.entries[i].size == 0}
        if fills:
            rest = {i: d for i, d in replacements.items() if i not in fills}
            return Ofs3(self.rewrite(rest) if rest else self.raw)._fill(fills)
        align = self.alignment
        spans = sorted((e.offset, e.offset + e.size) for e in self.entries if e.size)
        # (start, old_end, new bytes) for each replaced child, in disc order
        edits = []
        for i, data in replacements.items():
            e = self.entries[i]
            if e.size == 0:
                raise ValueError(f"entry {i} is empty; cannot replace")
            start, end = e.offset, e.offset + e.size
            if sum(s < end and start < t for s, t in spans) > 1:
                raise ValueError(f"entry {i} overlaps or shares data with another child; not supported")
            if data == self.child(i):
                continue
            edits.append((start, end, data))
        if not edits:
            return self.raw
        edits.sort()

        # Each edit grows the file by `delta` (a multiple of `align`, never negative).
        deltas = []
        for start, end, data in edits:
            grow = len(data) - (end - start)
            deltas.append(-(-grow // align) * align if grow > 0 else 0)

        def new_pos(v: int) -> int:
            return v + sum(d for (s, e, _), d in zip(edits, deltas) if e <= v)

        out = bytearray()
        cursor = 0
        for (start, end, data), d in zip(edits, deltas):
            out += self.raw[BASE + cursor:BASE + start] if cursor else self.raw[:BASE + start]
            out += data
            out += bytes((end - start) + d - len(data))
            cursor = end
        out += self.raw[BASE + cursor:]

        width = 12 if self.named else 8
        for i, e in enumerate(self.entries):
            off = 20 + i * width
            struct.pack_into("<II", out, off, new_pos(e.offset),
                             len(replacements[i]) if i in replacements else e.size)
            if self.named:
                struct.pack_into("<I", out, off + 8, new_pos(e.name_offset))
        struct.pack_into("<I", out, 12, new_pos(self.total))
        return bytes(out)

    def _fill(self, fills: dict[int, bytes]) -> bytes:
        """Give empty entries (size 0) data: appended after the last child, aligned, so no other child moves
        (S13, D-030: captions of the diary's free drawings). Only for unnamed archives that end at `total`."""
        if self.named or len(self.raw) != BASE + self.total:
            raise ValueError("can only fill empty entries of an unnamed archive that ends at its data")
        align = self.alignment
        out = bytearray(self.raw)
        for i in sorted(fills):
            data = fills[i]
            if self.entries[i].size or not data:
                raise ValueError(f"entry {i}: not an empty entry, or no data to fill it with")
            pos = len(out) - BASE
            struct.pack_into("<II", out, 20 + i * 8, pos, len(data))
            out += data + bytes(-len(data) % align)
        struct.pack_into("<I", out, 12, len(out) - BASE)
        return bytes(out)
