"""`boku4 dis`: disassemble the static EBOOT (work/eboot/base.elf) for reverse engineering.

Addresses are virtual addresses (research/eboot.md). Output holds game code, so it is
printed to the terminal only and never written into the repo. capstone is BSD-3.
"""

from __future__ import annotations

import struct
from pathlib import Path

from boku4 import config, prx

BASE_ELF = config.WORK / "eboot" / "base.elf"


def _image(path: Path = BASE_ELF) -> tuple[bytes, int, int]:
    return image_of(path.read_bytes())


def image_of(elf: bytes) -> tuple[bytes, int, int]:
    """(memory, lowest vaddr, end) of a static ELF's loaded segments."""
    p = prx.Prx.parse(elf)
    lo = min(s.vaddr for s in p.loads)
    hi = max(s.vaddr + s.filesz for s in p.loads)
    mem = bytearray(hi - lo)
    for s in p.loads:
        mem[s.vaddr - lo:s.vaddr - lo + s.filesz] = p.data[s.offset:s.offset + s.filesz]
    return bytes(mem), lo, hi


def _cs():
    from capstone import CS_ARCH_MIPS, CS_MODE_LITTLE_ENDIAN, CS_MODE_MIPS32, Cs
    return Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)


_REG = ("zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 "
        "s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra").split()
_ALLEGREX_SPECIAL = {0x1C: "madd", 0x1D: "maddu", 0x2C: "max", 0x2D: "min", 0x2E: "msub", 0x2F: "msubu"}


def _allegrex(w: int) -> str:
    """The few Allegrex (PSP) instructions capstone's MIPS32 does not know; else a raw word."""
    rs, rt, rd = (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31
    if w >> 26 == 0 and (w & 0x3F) in _ALLEGREX_SPECIAL:
        name = _ALLEGREX_SPECIAL[w & 0x3F]
        regs = f"${_REG[rd]}, ${_REG[rs]}, ${_REG[rt]}" if name in ("max", "min") else f"${_REG[rs]}, ${_REG[rt]}"
        return f"{name:8s} {regs}"
    return f"{'.word':8s} 0x{w:08X}"


def disasm(start: int, count: int) -> list[str]:
    """`count` words from `start`; words capstone cannot decode are shown by `_allegrex` and skipped."""
    mem, lo, _ = _image()
    out, addr, end = [], start, start + count * 4
    cs = _cs()
    while addr < end:
        got = False
        for i in cs.disasm(mem[addr - lo:end - lo], addr):
            out.append(f"{i.address:08X}  {i.mnemonic:8s} {i.op_str}")
            addr = i.address + 4
            got = True
        if addr < end:
            if got and addr >= end:
                break
            w = struct.unpack_from("<I", mem, addr - lo)[0]
            out.append(f"{addr:08X}  {_allegrex(w)}")
            addr += 4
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
