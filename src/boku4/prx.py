"""PSP PRX (relocatable ELF) reader, relocator and writer.

Format facts and the free-space strategy are in research/eboot.md.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

ET_EXEC = 2
ET_PRX = 0xFFA0
PT_LOAD = 1
PT_PSPREL = 0x700000A0  # 8-byte relocations: r_offset, r_info (type | ofsbase<<8 | addrbase<<16)

R_NONE, R_32, R_26, R_HI16, R_LO16 = 0, 2, 4, 5, 6
EHDR = struct.Struct("<16sHHIIIIIHHHHHH")
PHDR = struct.Struct("<8I")
MAIN_BASE = 0x08804000  # where the main module loads (PPSSPP hle.module.list, S02)


@dataclass
class Segment:
    type: int
    offset: int
    vaddr: int
    paddr: int
    filesz: int
    memsz: int
    flags: int
    align: int

    def pack(self) -> bytes:
        return PHDR.pack(self.type, self.offset, self.vaddr, self.paddr, self.filesz,
                         self.memsz, self.flags, self.align)


@dataclass
class Reloc:
    offset: int  # relative to segment `ofsbase`
    type: int
    ofsbase: int
    addrbase: int

    def pack(self) -> bytes:
        return struct.pack("<II", self.offset, self.type | self.ofsbase << 8 | self.addrbase << 16)


@dataclass
class Prx:
    ident: bytes
    etype: int
    machine: int
    entry: int
    flags: int
    segments: list[Segment]
    data: bytes  # the whole file
    relocs: list[Reloc] = field(default_factory=list)

    @classmethod
    def parse(cls, data: bytes) -> "Prx":
        e = EHDR.unpack_from(data, 0)
        if e[0][:4] != b"\x7fELF":
            raise ValueError("not an ELF (encrypted ~PSP? decrypt it first)")
        segs = [Segment(*PHDR.unpack_from(data, e[5] + i * PHDR.size)) for i in range(e[10])]
        p = cls(e[0], e[1], e[2], e[4], e[7], segs, data)
        for s in segs:
            if s.type == PT_PSPREL:
                for off in range(s.offset, s.offset + s.filesz, 8):
                    o, info = struct.unpack_from("<II", data, off)
                    p.relocs.append(Reloc(o, info & 0xFF, info >> 8 & 0xFF, info >> 16 & 0xFF))
        return p

    @property
    def loads(self) -> list[Segment]:
        return [s for s in self.segments if s.type == PT_LOAD]

    def image(self) -> bytearray:
        """Memory image from vaddr 0 to the end of the last PT_LOAD (bss zero-filled)."""
        end = max(s.vaddr + s.memsz for s in self.loads)
        mem = bytearray(end)
        for s in self.loads:
            mem[s.vaddr:s.vaddr + s.filesz] = self.data[s.offset:s.offset + s.filesz]
        return mem

    def relocate(self, base: int) -> bytearray:
        """Memory image with every relocation applied for a load at `base`.

        R_HI16 pairs with the next R_LO16 in table order, as the PSP loader does: the
        high half is rounded so that adding the sign-extended low half lands right.
        """
        mem = self.image()
        seg_va = [s.vaddr for s in self.segments]
        rs = self.relocs
        for i, r in enumerate(rs):
            if r.type == R_NONE:
                continue
            at = seg_va[r.ofsbase] + r.offset
            to = base + seg_va[r.addrbase]
            op = struct.unpack_from("<I", mem, at)[0]
            if r.type == R_32:
                op = (op + to) & 0xFFFFFFFF
            elif r.type == R_26:
                tgt = ((op & 0x03FFFFFF) << 2) + to
                op = (op & 0xFC000000) | (tgt >> 2 & 0x03FFFFFF)
            elif r.type == R_HI16:
                lo = next((x for x in rs[i + 1:] if x.type == R_LO16), None)
                if lo is None:
                    raise ValueError(f"HI16 at {at:#x} has no LO16")
                lo_op = struct.unpack_from("<I", mem, seg_va[lo.ofsbase] + lo.offset)[0]
                full = ((op & 0xFFFF) << 16) + _s16(lo_op & 0xFFFF) + to
                op = (op & 0xFFFF0000) | ((full + 0x8000) >> 16 & 0xFFFF)
            elif r.type == R_LO16:
                op = (op & 0xFFFF0000) | ((op + to) & 0xFFFF)
            else:
                raise ValueError(f"relocation type {r.type} at {at:#x} not handled")
            struct.pack_into("<I", mem, at, op)
        return mem


    def to_static(self, base: int = MAIN_BASE, extra: int = 0) -> bytes:
        """A non-relocatable ELF (ET_EXEC) with every relocation pre-applied at `base`.

        Only the PT_LOAD segments are kept (relocations and section headers go). With
        `extra` > 0, the last segment's bss becomes file bytes and `extra` zero bytes
        of free space follow it (16-byte aligned); see research/eboot.md.
        """
        mem = self.relocate(base)
        loads = self.loads
        hdr_end = EHDR.size + PHDR.size * len(loads)
        first = min(s.offset for s in loads)
        if hdr_end > first:
            raise ValueError("no room for the program headers")
        out = bytearray(self.data[:first])
        segs = []
        for i, s in enumerate(loads):
            pad = (-len(out)) % max(s.align, 1)
            out += bytes(pad)
            filesz, memsz = s.filesz, s.memsz
            if extra and i == len(loads) - 1:
                filesz = memsz = _align(s.memsz, 16) + extra
            segs.append(Segment(PT_LOAD, len(out), base + s.vaddr, s.paddr, filesz, memsz,
                                s.flags, s.align))
            body = mem[s.vaddr:s.vaddr + min(filesz, s.memsz)]
            out += body + bytes(filesz - len(body))
        EHDR.pack_into(out, 0, self.ident, ET_EXEC, self.machine, 1, base + self.entry,
                       EHDR.size, 0, self.flags, EHDR.size, PHDR.size, len(segs), 0, 0, 0)
        for i, s in enumerate(segs):
            out[EHDR.size + i * PHDR.size:EHDR.size + (i + 1) * PHDR.size] = s.pack()
        out[hdr_end:first] = bytes(first - hdr_end)
        return bytes(out)


def _align(v: int, a: int) -> int:
    return -(-v // a) * a


def _s16(v: int) -> int:
    return v - 0x10000 if v & 0x8000 else v
