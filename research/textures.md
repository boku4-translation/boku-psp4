# Textures

Code: `src/boku4/tim2.py` (codec), `src/boku4/textures.py` (overlays). Which images get English: D-032 to D-036 in DECISIONS.md; the inventory is in [surfaces.md](surfaces.md).

## Picture files
- One picture per PIM2 or TIM2 file: 16-byte file header, picture header at +0x10 (u32 total, CLUT size, image size; u16 header size, colours; u8 format, mip levels, CLUT type, image type; u16 width, height). Mip levels 0 and 1 both mean one level. Pixels follow the header, then the palettes.
- Image type 4 = 4 bpp (low nibble first), 5 = 8 bpp. **PIM2 is swizzled** (16-byte x 8-row blocks; a height that is no multiple of 8 ends in shorter blocks, as `sysdata.bin[18]`, 256x162), **TIM2 is linear**.
- CLUT type & 0x7F = 3: 32-bit RGBA. All UI and diary textures use it. Type 1 (16-bit) is in the 3D sea, insect and fish model textures: RGBA 5551, R in the low 5 bits, A in bit 15 (decoded S13; `tim2` expands to RGBA8 and packs back exactly, new overlay colours are rounded to 5551; all 1216 `3dmap_gz` pictures round-trip byte-identically). Type 0 images in `photo_img` and `mochimono`: not decoded yet.
- Round trip: every 32-bit picture on the disc re-encodes byte for byte.
- A texture with several palettes (fish dishes, medals) only looked undecodable in S05: each BUV sprite names its palette.

## BUV sprite table
`BUV\0` at +0x40 when the header is longer than 0x30: u32 count, then 12 bytes per sprite: u16 x, y, w, h, u16 CLUT start (in 16 colours), u8 pixel format (4 or 5), u8 CLUT format (3).
- **`BUW\0`** is the same table with 14-byte records: the 12 bytes above, then u8 0 and u8 0xFF (0x0F on about 500 sprites; meaning unknown, the codec keeps them). 641 pictures have one: 607 map atlases (`map_gz`), the 29 fish dish cards, 3 in `musi`, 2 in `system`.
- **The game reads it live** (seen by editing the loaded copy of `sysdata.bin[18]` in RAM): a sprite draws at its given top-left corner with the table's width and height. So a sprite can be moved in its atlas, and widened to the right, without code. Growing upward or to the left needs its draw position changed.
- Sprite draw call `0x088F2C44`: a0 = drawer, a1 = texture id, a2 = sprite, a3 = x, t0 = y, t1/t2 = w/h (-1 = from the BUV table). `0x088F21E0` sets its colour (a1-t0 = RGBA), which tints white ink (the desk's bubble labels are white ink tinted black).

- **Pixel format:** the game reads it from the GsTex0 word (picture header +0x18, bits 20-25: 0x14 = 4 bpp, 0x13 = 8 bpp), not from the image type (seen with the folded ksumo[2]). A BUV sprite's CLUT start works past 16 colours in an 8 bpp picture, so one picture can hold two 4 bpp layers (`tim2.fold`).

## Field prompts
`0x08829BC4` draws one sprite of `sysdata.bin[18]` per flag at y 250/251. The calls: `0x08829CA4` (sprite 7), `CD4` (9), `D30` (8), `D60` (0, 1, 6), `DB0` (2), `E24` (3), `E74` (4), `EA4` (5). A flag at object +0 forces a prompt.

- **The picture's size comes from its header too:** a 256x128 atlas grown to 256x256, or a 64x64 one to 256x64, draws correctly (PPSSPP, S12 part 2).

## Window layouts
Where a menu's sprites are drawn. Three kinds; the first two are data children next to the texture, edited by `[[layout]]`.
- **Sumo files** (`musi/*.bin` child 0, `musikago_data.bin` child 1): 16-byte records: s16 kind, u8 sprite, u8 texture, s16 x, y, w, h (-1 = BUV size), colour. A button guide has a black twin of the same sprite at (+1, +1).
- **Sized records** (`title` child 2, `nameentry` 4-7, `saveload` 5-8, `medal` 4, `memories` 4-5, `make_favorite` 4, `lupe` 3): s16 id (100 + sprite for texture 0, the sprite for texture 1), 0, x, y, **w, h**, flags. The size is not read from the BUV table, so a grown sprite is squeezed until its record grows too.
- **Bug sumo base and bouts** (`msumo2tx_sys.bin.gzx[7][1]`, 203 records of 16 bytes, drawn by index through `0x08958BE0`): u8 layer, u8 texture, u8 sprite, u8 z, s16 x, y, w, h (-1 = BUV size). Records 0-67 and 154-193 scroll with the view (origin -405, -156). 38-52 bubbles, 53-67 their labels (68 = label 18 on bubble 49), 154-158 and 192-196 the "in use" / "used" badges, 159-178 the portraits over them, 132-133 / 197-200 the guides. `tradenote.bin[0]` has the same form and draws msumo texture 1.
- **Eraser sumo** (`kesigomu/kesidata.bin[2]`, 132 records of 16 bytes, `0x089A6F70`): i32 layer, i32 z, s16 texture, sprite, x, y. 0x60 "winner", 0x61-0x7F the names, 0x80 / 0x83 "match" / draw.
- **Strips** are drawn by code with fixed x, y and a dark plate behind them (`asm/sumo.asm` lists every call): bug sumo `0x08958100` (a1 = texture: 5 = msumo[5], 7 = the beetle's textext; a3 = sprite, t0 = x, t1 = y) and the plate `0x08957C04`; numerals `0x08957DCC` (t3 = u offset). Move name: y 56, 36 or 20 by the sprite's height (below 180, below 208, more). textext sprite = move id - the species' first move id.
- **EBOOT tables** (s16 sprite, x, y; ended by -1): the poster's No. 31 sticker is drawn at (396, 123); food `0x08AA1154`, erasers `0x08AA0D00`, config `0x08AA0A34`, name entry and fishing `0x08AA1B78`; the bubbles in `asm/bubbles.asm`. Others are constants in code (`0x088F2C44` calls): win rate `0x08866808`, title hand `0x088AA120`.

## Map menus
The pictures of a map's child 10 (research/surfaces.md "Map menu lists") were not in the S05 triage. Byte copies in every map of the surface: SHOP [0] (guides), TURI [0] (fishing guides, "cm", a bait note), KIGA [0] (guides) and [1] (the diary in the bag), TAIK [0] (drum game: scores, "miss", bonus) and [1] (button help), C08xxx [0] (OK guide, right/wrong stamps).

- **Layouts** are sized records in child 3 and 4 (TAIK: 3 and 4, TURI: 3, KIGA: 3 and 4, C08: 1), byte copies too. A C08 stamp and the 12 C08 pictures are in no text surface.
- **Catch screen:** `0x089B2710` (texts at fixed x, numbers `0x089B0F6C`; t1 = 1 puts a colon in front). **Diary entry:** `0x0887E3FC` with places in `0x08AA2170` (0x30 bytes per kind and quadrant: 4-7 fish, 8-11 insects; +4 unit, +8 time, +0x24 size), time cell `0x0887C8E4` (asm/catch.asm).

## Diary images
Each `diary_img/*.tm2.arn` is also a gzip member of `diary_n.bin` or `diary_dfi.bin`; the build finds the copy by its hash and replaces it too.

## Fish dish cards
`system/fish_food/ffd01..30.pm2.gzx` (no ffd17): one 256x128 8 bpp PIM2 each with a BUW table of 2 sprites: 0 = the bubble's tail (216, 0, 32x40, palette 0), 1 = the card (0, 0, 216x120), the dish name in its lower part. ffd01 has one palette; on the other 28 the card names **CLUT start 16, palette 1**. Their palette 0 is a byte copy of ffd01's (the same in all 28, a converter leftover), which is why the S05 thumbnails, decoded with palette 0, looked noisy. Picture rows 120-127 are unused.
- **Code:** `0x088214E0` is the script command FishFood (a0: 0 load, 1 show, 2 wait). Load `0x0882A1B4`: the dish number is flag 0xDD (`0x08806498` reads flags: the byte at [`0x08AC5BDC`] + id + 0x9978), the path from `0x08AB15A4`, the object at `0x08AD6D9C` (texture handle at +0xC). Show starts a task (`0x088D1E74`, entry `0x0882A0C8`): it draws for 30 frames, opens the message (`0x0892C440`), waits for it, draws 60 more and sets flag 0xE3. Draw `0x0882A02C`: sprite 0 at (256, 120), sprite 1 at (220, 0) through `0x088F2C44`.
- **PPSSPP (S13 part 3):** the loaded file in RAM keeps its BUW table and the draw goes by sprite, so the card draws with palette 1. Injecting load and show on the day-1 field state ran the task and the draw function, but nothing reached the screen there: **the card itself has not been seen in game** (needs a dinner after a catch).
