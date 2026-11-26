# Text surfaces, days, voice and layout (S05)

Every place the game shows Japanese, and how we get it out and back in. The per-surface table is
[surfaces.tsv](surfaces.tsv). Findings are ours, from the imported disc. No disc bytes or game
sentences are quoted. Code: `src/boku4/scriptpack.py` (`script-pack`).

## Map dialogue (the bulk)
Covered in [event-bytecode.md](event-bytecode.md): 22,373 texts in 413 maps, **3,869 unique**.
Path in and out exist (`extract`, `build --text`).

## Days
The game runs over the summer holiday, one day at a time. Each text gets a day by these rules, in order (`scriptpack.lines`):

| Rule | Basis | Texts |
|---|---|---|
| `voice` | The voice clip ID `DDDDDD_NN`: its first two digits when they are 01-32. 00 is generic and 9x is system | 8,117 |
| `cond` | The event's condition table [1] has a record (0x0B, var 5, value) with a single value | 4,769 |
| `near` | The nearest voiced line in the same event | 5,312 |
| `any` | No evidence | 4,175 |

- **Condition table** (event sub-table [1]): `u32 size, u8[3], u8 count, u32 0`, then `count` records of `u16 op, u16 var, u32 value`. Seen ops: 0x0B and 0x0A on vars 2, 3, 5, 6, 7, plus ops 0/1 on vars 0x200-0x600 and many op/var pairs that look like flag tests (for example var 0x102).
- **var 5 looks like the day but is not settled.** (0x0B, 5, v) equals the voice prefix in 109 single-prefix events, but 0x0A records do not fit a simple upper bound. The 01 voice prefix is also not a pure day: 7,651 texts land on day 1, many of them general chat in the large hub maps (B05, C08). **The placement is approximate.** S07 (warp states) must decode the day variable in RAM. Then `scenes.tsv` can be rebuilt from the real conditions.
- The plan's "608 maps" are 607 maps plus `evver.bin`. Map names are `<area letter><2-digit place><3-digit variant>`. Variants of one place often hold identical events, which is why 22,373 texts dedupe to 3,869.

## Voice
- Banks: `cdimg/sound/voice/EV<6 digits>.sgd`, 618 SGXD files (126 MB). A clip is named `DDDDDD_NN` inside its bank. There are 3,014 named clips.
- **9,941 texts are voiced**: exactly those whose pair has the voice offset set. 9,821 of them name a clip that exists in a bank. 120 name a clip that was not found by name (maybe a naming variant; S14).
- 6,509 texts carry a clip ID but no voice offset, and no bank has those clips: unrecorded lines. 5,923 texts have no ID.
- `work/text/scenes.tsv` has a `voiced` column. Joining a line to its clip by ID is enough for S14's subtitles.

## Layout (map dialogue)
Measured on PPSSPP captures at 3x (`work/smoke.png`, `work/s04/longer.png`). Numbers are in [../translation/layout.toml](../translation/layout.toml).
- Vertical columns, right to left, white text on a dark gradient at the right edge (no box). 16 px cells, 16 px down a column, 20 px between columns. The first column's cells start at x 454, y 14.
- No wrap: a column runs off the bottom after 16 cells. The game's own lines use at most 15 cells, except 62 lines of 18-19 that start with a speaker name.
- A page holds up to 3 columns (99.9% of pages). 43 pages use 4-9 columns (lists and letters).
- Text pages: 77% of texts are one page; the longest has 11.
- English (horizontal, VWF) is S06's design. layout.toml keeps the English section unset until then.

## Script pack (`boku4 script-pack`)
- `work/script-ja.txt` (never committed): day, then scene (`map:event`), then `id | speaker | text`. Each distinct line is written once, where it first appears in that order. Repeats are counted in the scene header. `work/text/scenes.tsv` maps every ID, repeats included, to its day, scene, voiced flag and first ID.
- The speaker is the text before the first quote or thought bracket.
- **Size (2026-11-25):** 5,072 lines, 252,048 characters: 118,708 non-ASCII (Japanese) and 133,340 ASCII (IDs, separators, `{n}`/`{p:N}`). There is no offline token counter for Claude. The estimate is 1.0-1.35 tokens per Japanese character and about 1 token per 2.5-3 ASCII characters, so **about 170k-250k tokens**. Non-map text (surfaces.tsv) adds to this.

## Other glyph text (non-map)
Per-surface rows: [surfaces.tsv](surfaces.tsv). Found by three parallel hunts (system and EBOOT, minigames, textures) and spot-checked.
- **All of it uses the same glyph cells and the dialogue font.** The minigames draw through the EBOOT with `sysdata.bin[3]` too.
- **Totals: about 2,530 unique strings (35,500 glyphs)**, against the map script's 3,869 strings (about 118k characters). The largest pieces are diary captions (797), insect sumo (790), AQ quiz files (331), the item/fish/eraser/food submenus (299) and the diary lists (269).
- **Formats.** Three shapes cover almost everything:
  - one string per OFS3 child;
  - a 0x8001-separated line list, some with no 0x8000 at the end (named `*.bms` in the minigame data);
  - map-format events (`sysdata.bin[14]`).
  The AQ quiz text is a block appended after the audio in `sound/aq/*.sgd`, located by a 20-byte footer that ends in `PSTE`.
- **Hard spots:**
  - **Line lists:** their item count and order are fixed, and whether the game looks items up by position is not confirmed.
  - **Assembled text:** insect nicknames (prefix + noun + suffix) and the eraser-sumo result line are built from fragments in Japanese word order.
  - **Name entry:** its kana keyboard and the EBOOT table that turns the name into the save title.
  - **`sysdata.bin[15]`** was thought to be a line-break table; S08 found it is the vertical-to-horizontal punctuation map (research/renderer.md). English needs no change.
- **The EBOOT** holds a glyph Yes/No and about 28 UTF-8 strings for the PSP save dialogs. The firmware draws those, so plain ASCII works. There is no Shift-JIS in the EBOOT.
- **`bn4qix.prx`** has 31 Shift-JIS strings from the emulator framework it wraps. The PRX has no font and no Shift-JIS decoder, so they are probably never shown. One look at the Qix options in PPSSPP settles it. The visible Qix manual is a texture.

## System text (S08)
Code: `src/boku4/systext.py` (registry, readers, patcher, gate). 33 surfaces, 3,745 texts, 2,580 unique (2026-11-26). `extract --check` proves each one: null round-trip byte-identical, then a grow/shrink stress.
- **Ids** are `CODE:child:item` (3-digit decimals): the child's index in its OFS3 (the file number for AQ) and the text's index in the child. Blank separator items are skipped but keep their index. The code is never letter + 5 digits, so it can't collide with a map id. System texts hash with a salt, so they never share a translation group with a map line (30 SYS14 lines do share).
- **S, strings:** each 0x8000-terminated string of a child is a text, and 0x8001 inside it is a line break the translator may change. Used by diary captions (child 8: 870 non-empty of 930; child 10: 30) and the descriptions in the item, fish and monkeshi submenus. The item submenu has one child with two identical strings.
- **L, line list:** items between 0x8001 (and 0x8000). The list may end with a 0x8001 and no 0x8000 (saveload[3], medal[2], memories[3], qix prompts, sysdata.bin[24][0] and [39]), or with 0x8001 0x8000 (the 0x8000 after a separator is no item), or with a plain 0x8000. Several 0x8000-terminated lists can share a child (basedata[5], submenu_insect[4], sysdata.bin[37]), and the patcher treats every terminator as fixed. **The patcher refuses a replacement holding 0x8000 or 0x8001**, so the item count never changes. Whether the game looks items up by position is not proven; the choice rows (yes/no) and the sumo labels very likely are. Digit lists (ten glyph digits) are lists too.
- **Sumo `.bms` children:** every `musi/*.bin` has its list as a named child (`text.bms` and similar); `viewstate_data.bin` has two. `basedata.bin[13..15]` are byte copies of `sumodata.bin[6..8]`, checked on the disc: the registry (`BASE`) patches both from one id set. `msumo2tx_sys.bin.gzx[7][4]` is the move-bout list.
- **AQ quiz** (`sound/aq/AQ00..81.sgd`, 82 files): after the audio comes a text block, then zero padding to a 16-byte multiple, then a **16-byte footer** `u32 block offset, u32 block offset (again), u32 block size in bytes, "PSTE"`. Proven on all 82 files (the 20-byte footer in the first notes is wrong: its first word is padding or the block's last word). The block holds 8-10 items split by 0x8001/0x8000: the question and three answers, then the three character lines, then a closing mark. A longer block moves nothing else; the patcher rewrites the block, its padding and the footer size, and the file gets longer. The SGXD header holds no size that covers the block.
- **Shared texts:** the fish names appear in `submenu_diary` [7][1], `submenu_fish` [2][35] and `sysdata.bin[24][0]`; digit lists and yes/no rows repeat across many surfaces. One English row covers all of them (same group).
- **Left out:** `submenu_diary.bin.gzx[9]` (150 children with a lone blank cell, no text), the sprite-rectangle children (BTL tables) in the same files, and the surfaces other work owns (name entry, the punctuation-form map, EBOOT, qix SJIS).
- **Not proven:** all `build --lang` output has been boot-checked only to the first dialogue; no menu was opened in PPSSPP. Texts longer than the original may overflow their menu (`max_px` in `translation/layout.toml` is unset).

## Textures and movies (triage)
- **Formats.** Every PIM2 is swizzled, 4 or 8 bpp, with 32-bit palettes, and UI atlases carry a `BUV` sprite-rectangle table. Diary `.tm2.arn` files are plain TIM2, 8 bpp, not swizzled. Some 8 bpp palettes (fish dishes, medals) do not decode yet, probably because they hold several palettes. No encoder exists yet (S12).
- **Diaries are stored twice.** Each of the 502 diary images exists in `diary_img/` and again, byte for byte, as a gzip member of `diary_n.bin` (271) or `diary_dfi.bin` (231). Patch both copies unless S13 finds which one the game reads.
- **Map backgrounds** (slot 6) are texture atlases with time-of-day variants. Sizes are fixed, and each variant needs the same edit.

| Tier | Images with Japanese | What |
|---|---|---|
| must | about 73 | title (3), field prompts (3), pause and sub-menus (20), other system menus (12), the 14 diary hint memos, insect-sumo UI (21), eraser-sumo UI (3) |
| should | about 189 | diary day headers (31), diary drawing captions (~35), fish dish cards (29), sumo move strips (13), map signage (~39), cutscene stills (~28), 3D sea signs (~12), PIC0 and ICON0 |
| could | about 39 | eraser figure decals (28), effects, a few plain diary drawings |

- The sumo move names and bout captions are vertical brush-script strips. English may need new sizes and code support for their sprite rectangles.
- **Movies:**
  - `mv01` (203 s) and `mv03` (285 s) have burned-in Japanese: staff credits, a title card and signs.
  - The five `mv02` files (30 s each) have no text.
  - No PMF has an audio track. Their audio is separate sound data, so whether there is speech to subtitle is open for S14.
  - The plan's subtitle overlay (S14) does not touch the burned-in credits.

## Name entry (S08)
The name-entry screen (new game, after the title) and the save title. Found statically (`boku4 dis`) and from a capture of the screen; no game text quoted.
- **`system/nameentry.bin.gzx`** (gzx > OFS3, 8 children): 0 and 1 PIM2 textures; **2 a line list** (0x8001 rows): the prompts, the two tab labels, "back", the class pickers (digits 1-9 and letters A-I as full-width cells), then the keyboard as **5-key rows**: 20 hiragana rows, then the katakana rows, then a symbol row. Rows alternate between the left and right block of the 10 x 10 grid. A full-width space (cell 0x000) is a gap, not a key. Children 3-7 are window layouts (records of id, x, y, w, h, flags; ending 0xFFFF 0xFFFF), not key maps.
- **The name is stored as key indices**, one u8 per key, 0xFF-terminated: index = the key's position in keyboard order with gaps skipped (digits 1-9, a space, A-I, then hiragana, small kana, voiced kana, symbols, katakana...).
- **Save title:** `0x0889F964` (dst, indices, max) concatenates, per index, the UTF-8 string from the pointer array at `0x08AC0658` (one pointer per index) into the 4-byte slots at `0x08AB2434` (189 slots, NUL-padded). Its two callers (`0x0889D118`, `0x0889D3B0`, the save dialogs) pass **max 4**: a name is at most 4 keys.
- **Checked in PPSSPP (S08):** cells written over a keyboard row in RAM are drawn at once (the rows are drawn from the loaded child 2), but a typed key still shows the old character: the screen builds an 8-byte-per-key table in bss at `0x08AB80C0` when it loads. So the keyboard and the typed name both come from child 2 on disc, read once at load.
- **The keys draw as ordinary strings**, so our proportional advance (`widths.bin`) packs Latin keys together while the cursor moves on the fixed 16 px grid. Latin keys need fixed-width drawing on this screen: either a second set of centred Latin cells marked fixed-width in `widths.bin`, or an asm exception to the advance hook while the name-entry proc runs. The first needs no asm: 111 zero-use kanji cells are still free after the charmap (S08 count), enough for A-Z, a-z, 0-9, a few punctuation keys and about 40 accented letters, each drawn centred in its 16 px cell with width 0 (fixed advance) in `widths.bin`.
- **Latin plan (D-007.3):** keep the grid and the index scheme; put our Latin cells in the keyboard rows of child 2 (data, through the system-text path), and write the matching ASCII / Latin-1 UTF-8 into the same slots (fits: 4 bytes each) with an EBOOT patch. Open: how the screen and the diary cover turn an index back into a cell (if they read child 2, nothing else is needed), and whether 4 letters is enough for English names (the game state buffer at +0x2A would have to grow; owner call).
