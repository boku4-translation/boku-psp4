# Textures (S12)

Code: `src/boku4/tim2.py` (codec), `src/boku4/textures.py` (overlays). Triage and tiers: [surfaces.md](surfaces.md).

## Picture files
- One picture per PIM2 or TIM2 file: 16-byte file header, picture header at +0x10 (u32 total, CLUT size, image size; u16 header size, colours; u8 format, mip levels, CLUT type, image type; u16 width, height). Mip levels 0 and 1 both mean one level. Pixels follow the header, then the palettes.
- Image type 4 = 4 bpp (low nibble first), 5 = 8 bpp. **PIM2 is swizzled** (16-byte x 8-row blocks; a height that is no multiple of 8 ends in shorter blocks, as `sysdata.bin[18]`, 256x162), **TIM2 is linear**.
- CLUT type & 0x7F = 3: 32-bit RGBA. All UI and diary textures use it. Type 1 (16-bit) is in the 3D sea, insect and fish model textures, type 0 images in `photo_img` and `mochimono`: not decoded yet (S13 if the 3D sea signs need it).
- Round trip: every 32-bit picture on the disc re-encodes byte for byte.
- A texture with several palettes (fish dishes, medals) only looked undecodable in S05: each BUV sprite names its palette.

## BUV sprite table
`BUV\0` at +0x40 when the header is longer than 0x30: u32 count, then 12 bytes per sprite: u16 x, y, w, h, u16 CLUT start (in 16 colours), u8 pixel format (4 or 5), u8 CLUT format (3).
- **The game reads it live** (seen by editing the loaded copy of `sysdata.bin[18]` in RAM): a sprite draws at its given top-left corner with the table's width and height. So a sprite can be moved in its atlas, and widened to the right, without code. Growing upward or to the left needs its draw position changed.
- Sprite draw call `0x088F2C44`: a0 = drawer, a1 = texture id, a2 = sprite, a3 = x, t0 = y, t1/t2 = w/h (-1 = from the BUV table). `0x088F21E0` sets its colour (a1-t0 = RGBA), which tints white ink (the desk's bubble labels are white ink tinted black).

## Field prompts
`0x08829BC4` draws one sprite of `sysdata.bin[18]` per flag at y 250/251; `asm/prompts.asm` lists the calls and lifts them 12 px. A flag at object +0 forces a prompt.

## Diary images
Each `diary_img/*.tm2.arn` is also a gzip member of `diary_n.bin` or `diary_dfi.bin`; the build finds the copy by its hash and replaces it too.
