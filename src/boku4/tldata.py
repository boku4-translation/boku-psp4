"""Translation data for the EBOOT (S15, docs/payload-format.md).

The code record (armips, `eboot.patch.json`) never changes with the translation. Everything made from
the translation is written here, by Python, after the record is applied, at build and at patch time:
  fixed   our bytes at fixed places in the game's data: the EBOOT strings written in place (ebtext),
          the name-entry save-title slots (translation.name_slots);
  area    the translation area from `tl_area` (the end of our code) to the end of the free space:
          a header (u32 movie pack, u32 voice pack: absolute addresses, 0 = none; asm/subs.asm and
          asm/vox.asm read it), the moved beetle names (their pointer table is repointed), the movie
          pack (subtitles.pack) and the voice pack (subtitles.vox_pack).
"""

from __future__ import annotations

import struct
from collections.abc import Callable
from dataclasses import dataclass, field

HEADER = 8


@dataclass
class TlData:
    fixed: list[tuple[int, bytes]] = field(default_factory=list)   # (vaddr, bytes)
    moved: list[tuple[int, bytes]] = field(default_factory=list)   # (pointer word's vaddr, string + NUL)
    subs: bytes = b""
    vox: bytes = b""


def make(lang: str, texts: dict[str, str], enc: Callable[[str], list[int]], img, log=print) -> TlData:
    """The translation data of `lang` for the base image `img` (boku4.dis image: memory, base, end).
    `texts` are the build's notation texts (translation.texts_for_build)."""
    from boku4 import ebtext, latinfont, subtitles, translation

    out = TlData()
    pats = ebtext.patches(ebtext.by_id(img), texts, enc)
    for addr, unit, data in pats:
        (out.moved if unit == "moved" else out.fixed).append((addr, data))
    if pats:
        log(f"EBOOT text: {len(pats)} strings")
    slots = translation.name_slots(lang, latinfont.load_charmap())
    if slots is not None:
        out.fixed += translation.name_slot_writes(slots, translation.name_ptrs(img))
        log("name entry: save-title slots from the NENT key rows")
    out.vox = subtitles.vox_pack(lang, log)
    out.subs = subtitles.pack(lang, log)
    return out


def writes(data: TlData, area: int, end: int) -> list[tuple[int, bytes]]:
    """Every (vaddr, bytes) write: the fixed ones, then the area laid out from `area` (< `end`)."""
    out = list(data.fixed)
    pos = area + HEADER
    for ptr, s in data.moved:
        out += [(pos, s), (ptr, struct.pack("<I", pos))]
        pos += len(s)
    packs = []
    for blob in (data.subs, data.vox):
        pos = -(-pos // 4) * 4
        packs.append(pos if blob else 0)
        if blob:
            out.append((pos, blob))
            pos += len(blob)
    if pos > end:
        raise ValueError(f"translation area overflow: {pos - area} bytes from {area:#x}, room {end - area} "
                         "(grow FREE_SIZE in src/boku4/eboot.py)")
    out.append((area, struct.pack("<II", *packs)))
    return out


def apply(elf: bytes, headersize: int, area: int, end: int, data: TlData) -> bytes:
    """`elf` (the code-patched EBOOT) with the translation data written in."""
    out = bytearray(elf)
    for addr, b in writes(data, area, end):
        off = addr - headersize
        if off < 0 or off + len(b) > len(out):
            raise ValueError(f"translation write at {addr:#x} is outside the EBOOT")
        out[off:off + len(b)] = b
    return bytes(out)
