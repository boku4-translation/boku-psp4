"""Heuristic text scan of map event data (S03 glyph cross-check).

Not the S04 extractor: it finds u16 runs that look like dialogue (glyph
indices plus 0x8001/0x8002 breaks, ending in 0x8000) without parsing the
bytecode, so it can miss strings or include junk. Good enough to decode
real text with the glyph table and spot mislabels from context.
"""

from __future__ import annotations

import struct
from collections.abc import Iterator

END, NEWLINE, PAGE = 0x8000, 0x8001, 0x8002
MAX_GLYPH = 0x624


def runs(slot: bytes, min_len: int = 4) -> Iterator[tuple[int, list[int]]]:
    """Yield (byte offset, u16 values incl. the 0x8000 end) for each candidate string."""
    n = len(slot) // 2
    w = struct.unpack(f"<{n}H", slot[: n * 2])
    start = None
    for i, x in enumerate(w):
        if x <= MAX_GLYPH or x in (NEWLINE, PAGE):
            if start is None:
                start = i
            continue
        if x == END and start is not None and i - start >= min_len:
            yield start * 2, list(w[start:i + 1])
        start = None


def decode(vals: list[int], table: dict[int, str]) -> str:
    out = []
    for v in vals:
        if v == END:
            break
        if v == NEWLINE:
            out.append("/")
        elif v == PAGE:
            out.append(" // ")
        else:
            out.append(table.get(v, f"{{G:{v:X}}}"))
    return "".join(out)
