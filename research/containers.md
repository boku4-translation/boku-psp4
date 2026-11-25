# Containers (S01)

How UCJS-10095 v1.02 packs its data, from the bottom layer up. Findings are ours, from the imported disc. No disc bytes are quoted. Code: `src/boku4/iso.py`, `dfi.py`, `containers.py`, `build.py`.

## Layers
```
ISO9660 image
  PSP_GAME/USRDIR/cdimg.idx    DFI index
  PSP_GAME/USRDIR/cdimg0.img   packed data image (~515 MB), 3,161 files in 18 top dirs
    member = raw | gzip | gzx | OFS3
      gzip / gzx -> payload is usually an OFS3 (914/948 gzip, 224/253 gzx)
      OFS3 children may again be gzip / OFS3 ...
```
Top-level member kinds: 1,392 raw, 948 gzip, 253 gzx, 568 bare OFS3. Fully unpacked, the disc has 33,861 leaves. The largest dirs are `model/` (1,080), `sound/` (762), `map_gz/` (608) and `system/` (569).

## ISO9660
- Plain ISO9660 with 2048-byte sectors: no Joliet and no Rock Ridge.
- Every file starts on a 16-sector boundary.
- `cdimg0.img` is at LBA 57088. Only PIC0, PIC1, ICON0 and PARAM.SFO come after it, so growing it moves only those files.
- **Rewriter (`iso.rewrite`):**
  - A replacement that fits is written in place, and the rest of its extent is zero-filled.
  - A replacement that grows pushes every later file back by the growth rounded up to 16 sectors.
  - The both-endian LBA and size fields in each directory record are patched, plus the PVD volume size at `image+0x8050`.
  - Directories sit before the first file and never move.

## DFI (`cdimg.idx`)
- **Header:** `DFI\0`, u32 0x200, 8 zero bytes.
- **Entries:** 16 bytes each, little-endian, depth-first, with the root first.

| Field | Meaning |
|---|---|
| u16 is_dir | 1 = directory |
| u16 link | dir: subtree size (index distance to the next sibling), 0 = last child. File: 1 = more siblings follow, 0 = last child |
| u32 name | offset of a NUL-terminated ASCII name, **relative to the entry itself** |
| u32 sector | start in `cdimg0.img`, 2048-byte units |
| u32 size | bytes |

- The name strings follow the last entry. The root's name is the first string, so the entry count = root name offset / 16.
- **Pitfall:** a directory's link is its *subtree* size, not its child count. Treating it as a child count works for flat directories and breaks on nested ones.
- **Packing:** members are tightly packed in index order. Each starts on a 16-sector boundary, with zero padding up to the next member. Empty members have sector 0 and size 0. `dfi.pack` rebuilds both files by this rule, so a repack with nothing changed is byte-identical.

## gzip and gzx
- **gzip:** one RFC 1952 member.
  - FLG is FNAME only (the original file name), OS = 11 (NTFS), XFL is 0 or 2.
  - No trailing data after the 8-byte CRC/ISIZE footer.
- **gzx:** `gzx\0`, then u32 uncompressed size, 8 zero bytes, then one gzip member as above.
- **Recompression:** Python 3.14's zlib (zlib-ng) does not reproduce the original deflate streams. Only 50 of 948 members come out byte-identical. So builds pass untouched members through as-is and recompress only what changed. The game accepts our streams: `build --recompress` boots.

## OFS3
- **Header (16 bytes):**
  - `OFS3`
  - u32 16 (header size)
  - u8 type
  - u8 0
  - u16 unknown (16, 64 or 320; no use found yet)
  - u32 total: end of the child data, relative
  - u32 count
- **Entries:** follow the header. Each is (u32 offset, u32 size), plus a u32 name offset when `type & 2`. **All offsets are relative to byte 16** (the end of the header).
- **Seen (type, unknown) pairs:**

| (type, unknown) | Count |
|---|---|
| (2, 64) | 759 |
| (0, 16) | 620 |
| (2, 320) | 195 |
| (2, 16) | 122 |
| (1, 16) | 8 |
| (0, 64) | 1 |
| (1, 0) | 1 |

- **Child alignment:** 16 bytes. Some archives happen to look 32-aligned.
- **Quirks a writer must keep:**
  - Name strings may sit after the data *or* in gaps between children.
  - Gap and padding bytes are not always zero, so they are copied, never regenerated.
  - Children may overlap. One archive, `system/sysdata.bin` member 1 > 2, has overlapping children, and the writer refuses to edit it. This matters if S08 needs that text.
- **Writer (`Ofs3.rewrite`), a splice:**
  - Each replaced child is written in its old place.
  - When a child grows, everything after it moves back by the growth rounded up to the alignment.
  - Every pointer (child offsets, name offsets, `total`) is remapped through one `new_pos()` function, so pointers into gaps follow too.
  - With no change, the input comes back unchanged.

## Verification (S01 gates)
- **Null build:** `boku4 build --null` is byte-identical to the original ISO.
- **Recompress build:** `boku4 build --recompress` recompresses 1,164 members, and all 33,861 leaves have identical content.
  - `boku4 emu` captures the title screen and matches the original's capture: mean luma distance 0.5. A capture before the title gives 175.
- **Grow build:** `--level 1` grows the image by 27 MB and shifts the ISO tail files. It also matches the title capture (0.3).
- **Writer stress test:** 9,481 random OFS3 child edits round-tripped.
