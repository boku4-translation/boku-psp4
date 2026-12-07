"""CSO (CISO v1) writer and reader (S15, our own; D-001.8).

Format: a 24-byte header ("CISO", u32 header size 0x18, u64 uncompressed size, u32 block size 2048,
u8 version 1, u8 index shift 0, 2 reserved bytes), then (blocks + 1) u32 index entries: the file
offset of each block (shifted right by the index shift); bit 31 set = the block is stored as is. Each
other block is raw deflate (no zlib header). A block that does not shrink is stored. PPSSPP and PSP
custom firmware read it. Output is deterministic: same input, same bytes.
"""

from __future__ import annotations

import os
import struct
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

MAGIC = b"CISO"
HEADER = 0x18
BLOCK = 2048
PLAIN = 0x80000000
CHUNK = 4096            # blocks per worker task (8 MB)


def _deflate(block: bytes, level: int) -> bytes:
    c = zlib.compressobj(level, zlib.DEFLATED, -15)
    return c.compress(block) + c.flush()


def _chunk(args: tuple[str, int, int, int]) -> list[bytes | None]:
    """Compressed blocks [first, first + n) of the file (None: store the block as is)."""
    path, first, n, level = args
    out: list[bytes | None] = []
    with open(path, "rb") as f:
        f.seek(first * BLOCK)
        data = f.read(n * BLOCK)
    for k in range(0, len(data), BLOCK):
        block = data[k:k + BLOCK]
        z = _deflate(block, level)
        out.append(z if len(z) < len(block) else None)
    return out


def write(iso: Path, out: Path, level: int = 9, jobs: int | None = None, log=print) -> int:
    """Compress `iso` into `out`; returns the CSO's size."""
    size = iso.stat().st_size
    if size % BLOCK:
        raise ValueError(f"{iso.name}: size {size} is not a whole number of 2048-byte sectors")
    blocks = size // BLOCK
    index = [0] * (blocks + 1)
    pos = HEADER + 4 * (blocks + 1)
    tasks = [(str(iso), b, min(CHUNK, blocks - b), level) for b in range(0, blocks, CHUNK)]
    tmp = out.with_suffix(out.suffix + ".tmp")
    with open(iso, "rb") as src, open(tmp, "wb") as dst:
        dst.write(struct.pack("<4sIQIBB2x", MAGIC, HEADER, size, BLOCK, 1, 0))
        dst.write(bytes(4 * (blocks + 1)))
        with ProcessPoolExecutor(max_workers=jobs or max(1, (os.cpu_count() or 2) - 1)) as pool:
            n = 0
            for chunk in pool.map(_chunk, tasks):
                for z in chunk:
                    if z is None:
                        src.seek(n * BLOCK)
                        z = src.read(BLOCK)
                        index[n] = pos | PLAIN
                    else:
                        index[n] = pos
                    dst.write(z)
                    pos += len(z)
                    n += 1
        index[blocks] = pos
        dst.seek(HEADER)
        dst.write(struct.pack(f"<{blocks + 1}I", *index))
    os.replace(tmp, out)
    log(f"cso: {out} ({pos} bytes, {100 * pos / size:.0f}% of the ISO)")
    return pos


def read(path: Path) -> bytes:
    """The whole uncompressed image (for checks)."""
    data = path.read_bytes()
    magic, header, size, block, ver, shift = struct.unpack_from("<4sIQIBB", data)
    if magic != MAGIC or ver > 1:
        raise ValueError(f"{path.name}: not a CISO v1 file")
    blocks = -(-size // block)
    index = struct.unpack_from(f"<{blocks + 1}I", data, header)
    out = bytearray()
    for n in range(blocks):
        a, b = (index[n] & ~PLAIN) << shift, (index[n + 1] & ~PLAIN) << shift
        raw = data[a:b]
        out += raw if index[n] & PLAIN else zlib.decompress(raw, -15)
    return bytes(out[:size])
