"""DFI: the index (`cdimg.idx`) of the game's packed data image (`cdimg0.img`).

Format (all little-endian), see research/containers.md:
  header   16 bytes: b"DFI\\0", u32 0x200, 8 zero bytes
  entries  16 bytes each, depth-first, starting with the root "/":
             u16 is_dir
             u16 link   dir:  subtree size (index distance to the next sibling),
                              0 = last child of its parent
                        file: 1 = more siblings follow, 0 = last child
             u32 name   offset of a NUL-terminated ASCII name, relative to the entry
             u32 sector start in cdimg0.img, 2048-byte units (0 for dirs and empty files)
             u32 size   bytes (0 for dirs)
  names    NUL-terminated strings after the last entry

Files are packed in index order, each starting on a 16-sector boundary, and the
image is zero-padded to a 16-sector boundary. `pack()` rebuilds both the image
and the index from that rule, so an unchanged repack is byte-identical.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Callable

MAGIC = b"DFI\x00"
SECTOR = 2048
ALIGN = 16  # sectors
ENTRY = struct.Struct("<HHIII")


@dataclass
class DfiFile:
    path: str      # "map_gz/M_A01000.bin.gz"
    index: int     # entry number in the index
    sector: int
    size: int


class DfiIndex:
    def __init__(self, data: bytes):
        if data[:4] != MAGIC:
            raise ValueError("not a DFI index")
        self.data = bytearray(data)
        # The root entry's name is the first string, right after the last entry.
        _, _, root_name_rel, _, _ = ENTRY.unpack_from(data, 16)
        self.count = root_name_rel // ENTRY.size
        self.files: list[DfiFile] = []
        self._walk(1, self.count, "")

    def _entry(self, i: int) -> tuple[int, int, str, int, int]:
        off = 16 + i * ENTRY.size
        is_dir, link, name_rel, sector, size = ENTRY.unpack_from(self.data, off)
        start = off + name_rel
        name = bytes(self.data[start:self.data.index(0, start)]).decode("ascii")
        return is_dir, link, name, sector, size

    def _walk(self, start: int, end: int, parent: str) -> None:
        i = start
        while i < end:
            is_dir, link, name, sector, size = self._entry(i)
            path = f"{parent}/{name}".lstrip("/")
            if is_dir:
                sub_end = i + link if link else end
                self._walk(i + 1, sub_end, path)
                i = sub_end
            else:
                self.files.append(DfiFile(path, i, sector, size))
                i += 1

    def find(self, path: str) -> DfiFile:
        for f in self.files:
            if f.path == path:
                return f
        raise KeyError(path)

    def set(self, f: DfiFile, sector: int, size: int) -> None:
        f.sector, f.size = sector, size
        struct.pack_into("<II", self.data, 16 + f.index * ENTRY.size + 8, sector, size)

    def to_bytes(self) -> bytes:
        return bytes(self.data)


def read_member(img: BinaryIO, f: DfiFile, img_offset: int = 0) -> bytes:
    img.seek(img_offset + f.sector * SECTOR)
    return img.read(f.size)


def pack(index: DfiIndex, out: BinaryIO, source: Callable[[DfiFile], bytes]) -> None:
    """Write a fresh cdimg0.img to `out` and update `index` in place.

    `source(f)` returns the bytes for each file (original or replaced).
    Files keep their index order; each starts on a 16-sector boundary.
    """
    sector = 0
    for f in sorted(index.files, key=lambda f: f.index):
        data = source(f)
        if not data:
            index.set(f, 0, 0)  # empty placeholder entries sit at sector 0
            continue
        out.write(data)
        used = (len(data) + SECTOR - 1) // SECTOR
        slot = -(-used // ALIGN) * ALIGN
        out.write(bytes(slot * SECTOR - len(data)))
        index.set(f, sector, len(data))
        sector += slot


def load(idx_path: Path) -> DfiIndex:
    return DfiIndex(idx_path.read_bytes())
