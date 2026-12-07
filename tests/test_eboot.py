"""EBOOT pipeline on synthetic ELFs (no disc needed): relocation and patch records."""

import struct

from boku4 import eboot, prx


def _prx(code: list[int], data: list[int], relocs: list[tuple[int, int, int, int]]) -> bytes:
    """PRX with code at vaddr 0, data at vaddr 0x100 and a PSP relocation segment."""
    ehdr, ph = prx.EHDR.size, prx.PHDR.size
    code_off, data_off = 0xC0, 0x1C0  # 3 program headers end at 0x94
    code_b = struct.pack(f"<{len(code)}I", *code)
    data_b = struct.pack(f"<{len(data)}I", *data)
    rel_b = b"".join(prx.Reloc(o, t, ob, ab).pack() for o, t, ob, ab in relocs)
    rel_off = data_off + len(data_b)
    out = bytearray(rel_off + len(rel_b))
    prx.EHDR.pack_into(out, 0, b"\x7fELF\x01\x01\x01" + bytes(9), prx.ET_PRX, 8, 1, 0, ehdr, 0,
                       0, ehdr, ph, 3, 0, 0, 0)
    segs = [prx.Segment(prx.PT_LOAD, code_off, 0, 0, len(code_b), len(code_b), 7, 0x10),
            prx.Segment(prx.PT_LOAD, data_off, 0x100, 0, len(data_b), len(data_b) + 0x20, 6, 0x10),
            prx.Segment(prx.PT_PSPREL, rel_off, 0, 0, len(rel_b), 0, 0, 0x10)]
    for i, s in enumerate(segs):
        out[ehdr + i * ph:ehdr + (i + 1) * ph] = s.pack()
    out[code_off:code_off + len(code_b)] = code_b
    out[data_off:data_off + len(data_b)] = data_b
    out[rel_off:] = rel_b
    return bytes(out)


def test_static_conversion_applies_psp_relocations_like_the_loader():
    # Catches: HI16 not rounded up when the paired LO16 is negative, R_26 not
    # adding the base, relocations read relative to the wrong segment, or the
    # static ELF keeping relative vaddrs. (The same rules matched PPSSPP's own
    # loader at all 113k relocation sites of the real EBOOT, see research/eboot.md.)
    base = 0x0880C000  # low half of base+0x100 is 0xC100: negative as a signed LO16
    code = [0x3C040000,   # lui a0, 0          HI16 -> data segment
            0x24840000,   # addiu a0, a0, 0    LO16 -> data segment
            0x0C000010]   # jal 0x40           R_26
    data = [0x00000008]   # pointer to code+8   R_32, written in the data segment
    relocs = [(0, prx.R_HI16, 0, 1), (4, prx.R_LO16, 0, 1), (8, prx.R_26, 0, 0), (0, prx.R_32, 1, 0)]
    out = prx.Prx.parse(prx.Prx.parse(_prx(code, data, relocs)).to_static(base, extra=0x40))

    assert out.etype == prx.ET_EXEC and [s.vaddr for s in out.loads] == [base, base + 0x100]
    words = lambda seg, n: struct.unpack_from(f"<{n}I", out.data, out.loads[seg].offset)
    lui, addiu, jal = words(0, 3)
    target = base + 0x100
    assert ((lui & 0xFFFF) << 16) + prx._s16(addiu & 0xFFFF) == target
    assert lui & 0xFFFF == 0x0881 and addiu & 0xFFFF == 0xC100
    assert (jal & 0x03FFFFFF) << 2 == (base + 0x40) & 0x0FFFFFFF
    assert words(1, 1)[0] == base + 8
    # bss became file bytes and the free space follows it, 16-byte aligned
    assert out.loads[1].filesz == out.loads[1].memsz == 0x30 + 0x40


def test_patch_record_holds_only_changed_words_and_copy_ops():
    # Catches: unchanged original words leaking into the record (an unchanged
    # word between two changed ones must split the op), copied original code
    # stored as data instead of a copy op, or apply not reproducing armips' output.
    hs = 0x08800000
    base = bytes(range(256)) * 2                       # stands in for original bytes
    layout = eboot.Layout(hs, hs + 0x100, hs + 0x200)
    patched = bytearray(base)
    patched[0x10:0x14] = b"\x11\x11\x11\x11"           # hook word
    patched[0x18:0x1C] = b"\x22\x22\x22\x22"           # 0x14 stays original
    patched[0x100:0x108] = base[0x40:0x48]             # displaced code, copied
    patched[0x108:0x10C] = b"\x33\x33\x33\x33"
    copies = [eboot.Copy(hs + 0x100, hs + 0x40, 8)]
    rec = eboot.make_record(base, bytes(patched), copies, layout, layout.free_end)

    assert eboot.apply_record(base, rec) == bytes(patched)
    data_ops = [o for o in rec["ops"] if "data" in o]
    assert [o["at"] for o in data_ops] == [f"{hs + 0x10:08x}", f"{hs + 0x18:08x}", f"{hs + 0x108:08x}"]
    for o in data_ops:
        at, d = int(o["at"], 16) - hs, bytes.fromhex(o["data"])
        assert all(d[i:i + 4] != base[at + i:at + i + 4] for i in range(0, len(d), 4))
    assert {"at": f"{hs + 0x100:08x}", "copy_from": f"{hs + 0x40:08x}", "size": 8} in rec["ops"]
