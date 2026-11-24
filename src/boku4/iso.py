"""Minimal ISO9660 reader and layout-preserving rewriter for PSP UMD images.

A PSP UMD image is plain ISO9660 with 2048-byte sectors (no Joliet, no Rock
Ridge). The rewriter keeps every byte outside the files it is told to replace,
so a build that replaces nothing is byte-identical to the input.

Replacement rules (file order on the disc never changes):
  - a new file that fits in the old extent's sectors is written in place and
    the rest of the extent is zero-filled;
  - a file that grows pushes every later file back by the growth, rounded up
    to ALIGN sectors (UCJS-10095 starts every file on a 16-sector boundary).
    Gaps between files are copied unchanged.
Directory records (LBA, size) and the PVD volume size are updated to match.
Directories themselves never move (they sit before the first file).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO, Iterator

SECTOR = 2048
PVD_LBA = 16
ALIGN = 16  # sectors


@dataclass
class Entry:
    path: str          # "PSP_GAME/USRDIR/cdimg0.img" (no version suffix)
    lba: int
    size: int
    is_dir: bool
    record_offset: int  # byte offset of this entry's directory record in the image
    children: list["Entry"] = field(default_factory=list)

    @property
    def sectors(self) -> int:
        return (self.size + SECTOR - 1) // SECTOR


def _both32(b: bytes, off: int) -> int:
    return struct.unpack_from("<I", b, off)[0]


class IsoImage:
    def __init__(self, f: BinaryIO):
        self.f = f
        pvd = self.read_sectors(PVD_LBA, 1)
        if pvd[0] != 1 or pvd[1:6] != b"CD001":
            raise ValueError("no ISO9660 primary volume descriptor at sector 16")
        self.pvd = pvd
        self.volume_sectors = _both32(pvd, 80)
        self.block_size = struct.unpack_from("<H", pvd, 128)[0]
        if self.block_size != SECTOR:
            raise ValueError(f"unsupported logical block size {self.block_size}")
        root_rec = pvd[156:156 + 34]
        self.root = Entry("", _both32(root_rec, 2), _both32(root_rec, 10), True,
                          PVD_LBA * SECTOR + 156)
        self._walk(self.root)

    @classmethod
    def open(cls, path: Path) -> "IsoImage":
        return cls(open(path, "rb"))

    def close(self) -> None:
        self.f.close()

    def __enter__(self) -> "IsoImage":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def read_sectors(self, lba: int, count: int) -> bytes:
        self.f.seek(lba * SECTOR)
        return self.f.read(count * SECTOR)

    def _walk(self, d: Entry) -> None:
        data = self.read_sectors(d.lba, d.sectors)
        pos = 0
        while pos < len(data):
            n = data[pos]
            if n == 0:  # records never cross a sector boundary: skip padding
                pos = (pos // SECTOR + 1) * SECTOR
                continue
            rec = data[pos:pos + n]
            name_len = rec[32]
            name = rec[33:33 + name_len]
            if name not in (b"\x00", b"\x01"):
                text = name.decode("ascii").split(";")[0]
                is_dir = bool(rec[25] & 0x02)
                child = Entry(f"{d.path}/{text}".lstrip("/"), _both32(rec, 2), _both32(rec, 10),
                              is_dir, d.lba * SECTOR + pos)
                d.children.append(child)
                if is_dir:
                    self._walk(child)
            pos += n

    def entries(self, d: Entry | None = None) -> Iterator[Entry]:
        for c in (d or self.root).children:
            yield c
            if c.is_dir:
                yield from self.entries(c)

    def files(self) -> list[Entry]:
        return sorted((e for e in self.entries() if not e.is_dir), key=lambda e: e.lba)

    def find(self, path: str) -> Entry:
        for e in self.entries():
            if e.path.lower() == path.lower():
                return e
        raise KeyError(path)

    def read_file(self, e: Entry) -> bytes:
        self.f.seek(e.lba * SECTOR)
        return self.f.read(e.size)

    def iter_file(self, e: Entry, chunk: int = 1 << 20) -> Iterator[bytes]:
        self.f.seek(e.lba * SECTOR)
        left = e.size
        while left:
            b = self.f.read(min(chunk, left))
            if not b:
                raise EOFError(e.path)
            left -= len(b)
            yield b


def _put_both32(buf: bytearray, off: int, value: int) -> None:
    struct.pack_into("<I", buf, off, value)
    struct.pack_into(">I", buf, off + 4, value)


def _value_size(value: bytes | Path) -> int:
    return value.stat().st_size if isinstance(value, Path) else len(value)


def _copy(src: BinaryIO, out: BinaryIO, offset: int, length: int) -> None:
    src.seek(offset)
    while length:
        b = src.read(min(1 << 22, length))
        if not b:
            raise EOFError(f"short read at {offset}")
        out.write(b)
        length -= len(b)


def _write_value(out: BinaryIO, value: bytes | Path) -> None:
    if isinstance(value, Path):
        with open(value, "rb") as f:
            while chunk := f.read(1 << 22):
                out.write(chunk)
    else:
        out.write(value)


def plan_layout(files: list[Entry], new_sizes: dict[str, int]) -> dict[str, int]:
    """New LBA for every file, given new sizes for some of them (in disc order)."""
    shift = 0
    lbas: dict[str, int] = {}
    for e in files:
        lbas[e.path] = e.lba + shift
        if e.path in new_sizes:
            grow = (new_sizes[e.path] + SECTOR - 1) // SECTOR - e.sectors
            if grow > 0:
                shift += -(-grow // ALIGN) * ALIGN
    return lbas


def rewrite(src: Path, dst: Path, replacements: dict[str, bytes | Path]) -> dict[str, tuple[int, int]]:
    """Write a copy of `src` to `dst` with the named files replaced.

    Returns {path: (lba, size)} for every file whose placement changed or was replaced.
    """
    src_size = Path(src).stat().st_size
    with IsoImage.open(src) as iso:
        files = iso.files()
        if files and min(e.lba for e in files) * SECTOR <= max(
                e.record_offset for e in iso.entries()):
            raise ValueError("directory records after the first file: layout not supported")
        repl = {iso.find(p).path: v for p, v in replacements.items()}
        sizes = {p: _value_size(v) for p, v in repl.items()}
        lbas = plan_layout(files, sizes)

        changed: dict[str, tuple[int, int]] = {}
        patches: list[tuple[int, bytes]] = []
        with open(dst, "wb") as out:
            pos_src = 0  # next source byte not yet copied
            for e in files:
                new_lba = lbas[e.path]
                # gap (or system area / descriptors / directories) before this file
                _copy(iso.f, out, pos_src, e.lba * SECTOR - pos_src)
                assert out.tell() == new_lba * SECTOR, (e.path, out.tell(), new_lba)
                if e.path in repl:
                    size = sizes[e.path]
                    _write_value(out, repl[e.path])
                    extent = max(e.sectors, (size + SECTOR - 1) // SECTOR)
                    out.write(b"\x00" * (extent * SECTOR - size))
                    # keep alignment padding so later files keep their 16-sector grid
                    grown = extent - e.sectors
                    if grown > 0:
                        out.write(b"\x00" * ((-(-grown // ALIGN) * ALIGN - grown) * SECTOR))
                else:
                    size = e.size
                    _copy(iso.f, out, e.lba * SECTOR, e.sectors * SECTOR)
                pos_src = (e.lba + e.sectors) * SECTOR
                if new_lba != e.lba or size != e.size or e.path in repl:
                    rec = bytearray(16)
                    _put_both32(rec, 0, new_lba)
                    _put_both32(rec, 8, size)
                    patches.append((e.record_offset + 2, bytes(rec)))
                    changed[e.path] = (new_lba, size)
            _copy(iso.f, out, pos_src, src_size - pos_src)  # tail after the last file
            total_sectors = out.tell() // SECTOR
            if total_sectors != iso.volume_sectors:
                pv = bytearray(8)
                _put_both32(pv, 0, total_sectors)
                patches.append((PVD_LBA * SECTOR + 80, bytes(pv)))
            for off, b in patches:
                out.seek(off)
                out.write(b)
    return changed
