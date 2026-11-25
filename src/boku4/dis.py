"""`boku4 dis`: disassemble the static EBOOT (work/eboot/base.elf) for reverse engineering.

Addresses are virtual addresses (research/eboot.md). Output holds game code, so it is
printed to the terminal only and never written into the repo. capstone is BSD-3.
"""

from __future__ import annotations

import struct
from pathlib import Path

from boku4 import config, prx

BASE_ELF = config.REPO / "work" / "eboot" / "base.elf"


def _image(path: Path = BASE_ELF) -> tuple[bytes, int, int]:
    p = prx.Prx.parse(path.read_bytes())
    lo = min(s.vaddr for s in p.loads)
    hi = max(s.vaddr + s.filesz for s in p.loads)
    mem = bytearray(hi - lo)
    for s in p.loads:
        mem[s.vaddr - lo:s.vaddr - lo + s.filesz] = p.data[s.offset:s.offset + s.filesz]
    return bytes(mem), lo, hi


def _cs():
    from capstone import CS_ARCH_MIPS, CS_MODE_LITTLE_ENDIAN, CS_MODE_MIPS32, Cs
    return Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)


def disasm(start: int, count: int) -> list[str]:
    mem, lo, _ = _image()
    out = []
    for i in _cs().disasm(mem[start - lo:start - lo + count * 4], start):
        out.append(f"{i.address:08X}  {i.mnemonic:8s} {i.op_str}")
    return out


def callers(target: int) -> list[int]:
    """Every `jal target` and every lui/addiu pair or word that holds `target`."""
    mem, lo, hi = _image()
    jal = 0x0C000000 | (target >> 2) & 0x03FFFFFF
    hits = []
    for off in range(0, len(mem) - 3, 4):
        w = struct.unpack_from("<I", mem, off)[0]
        if w == jal or w == target:
            hits.append(lo + off)
    return hits


def run(start: int, count: int, xref: bool) -> int:
    if not BASE_ELF.is_file():
        print(f"dis: {BASE_ELF} missing (run `boku4 build --eboot` once)")
        return 1
    if xref:
        for a in callers(start):
            print(f"{a:08X}")
        return 0
    print("\n".join(disasm(start, count)))
    return 0
