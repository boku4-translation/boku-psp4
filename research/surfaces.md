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
- **S14 decode** (`boku4 voice`, `work/voice/clips.tsv`): 761 banks (voice 618 EV + 143 named, bgm 59, aq 82, se 2), 8,000 clips, 3,336 distinct by PCM; all ATRAC3+ but one ATRAC3 and 43 PS-ADPCM. Clips are copied into many banks. Of the distinct sounds: 2,147 are named by a text (129 min; the dialogue box already subtitles them), **31 voice-only** (EV clips no text names, 1.3 min: 12 in the day-32 ending banks `EV3200xx`, the shared `700000_01..18` in 11 bank groups, `005022_00`), **817 bank-only** (19 min: `taiyo`, `taro`, `jiro`, `mei`, `kesi`, `musi000-418`, `musikago`, loaded by name from the EBOOT near file offset 0x2b1fe8; no text names them), bgm 55 (112 min), aq 254, se 32. `005000_06` is 3 s of silence and `!dummy` a 0.14 s blank.
- **Movies have no sound of their own:** the 7 PMFs (H.264 480x272, 29.97 fps; mv01 203.3 s, mv03 284.7 s, mv02_1-5 30.1 s) have no audio track, the EBOOT's movie table (`base.elf+0x2a21d0` file offset, 11 records of 0x11C: path, then 8, 0x200, 0x110; records 7-10 are mv01 again) holds no sound id, and no BGM bank has a movie's length. Which sound plays under each movie is open (S14).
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
  - **How the game reaches it (S08 parts 10-11, seen in PPSSPP):** script op **0x06** is the blocking system call: it calls the **+4 word** of entry n of the 8-byte table `0x08ABFAD0` (`0x0881D800`; op 0x02 calls the +0 word). The quiz is **function 0x7D** (`0x08823878`), called by the secret-base events C08000/C08100 event 135 and C08001-3/C08101-3 event 26 (+0x17E), after function 0x47 mode 1 (+0xBC). **Script variable 0xC7** picks `AQ%02d.sgd` (string `0x08AB14DC`, loaded by the voice player `0x088176FC`); `0x08903C70` checks `PSTE` and returns the block. The function splits the block at 0x8000 and **copies the items into the calling event's own texts, in place and with no bound**: item 0 (question and answers) into the text of the event's op 0x24 (found by scanning its bytecode), items 1-3 into the texts voiced `610000_00`, `_01`, `_02` (matched with the strings at `0x08AB1550`); the last item's low byte goes to **script variable 0xBF** (the right answer). So the character lines show as ordinary dialogue (speaker prefix and all), and the event texts are the buffers: **`build` pads them** (`events.quiz_buffers`, `extract.pad_quiz_buffers`) to the longest built AQ item. **The choice is dead code:** the op 0x03 just before it (an unconditional relative jump, `pc = op + 2 * rel`) always skips it, and no jump lands on it, in all 8 events: the question and answers never show. Variable 0xC8 (+0x1F4, op 0x05: rel, var, value, mode) picks the path: 0 = Junior's call then Pettan's wrong guess (refused), non-zero = Junior's call then Boku's answer (let in). Test ISO: `work/s08/probes/aq_iso.py` (H06000 event 0 replaced by the quiz event, its first fn 0x5B call made a fade-in), `aq_run.py [VAR=VAL...]`.
- **Hard spots:**
  - **Line lists:** their item count and order are fixed, and whether the game looks items up by position is not confirmed.
  - **Assembled text:** insect nicknames (prefix + noun + suffix) and the eraser-sumo result line are built from fragments in Japanese word order.
  - **Name entry:** its kana keyboard and the EBOOT table that turns the name into the save title.
  - **`sysdata.bin[15]`** was thought to be a line-break table; S08 found it is the vertical-to-horizontal punctuation map (research/renderer.md). English needs no change.
- **The EBOOT** holds a glyph Yes/No and about 28 UTF-8 strings for the PSP save dialogs. The firmware draws those, so plain ASCII works. There is no Shift-JIS in the EBOOT.
- **`bn4qix.prx`** has 31 Shift-JIS strings from the arcade-compilation framework it wraps: its own menu text (button mapping, sort orders by name/year/favourites, per-stage difficulty, player count, credits). **Never shown** (S08 part 12, PPSSPP on a test ISO): the PRX imports no font or utility library, and the 50-yen game shows only the arcade ROM's own English, textures (side panels, manual card: S12) and our QIXP ("Paused", "Quit the game? Yes/No") and QIXM texts. Not translated.
  - **How the game starts it:** the PRX is loaded by the `Bn4Qix` task (constructor `0x088598C8`, name `0x08AB1AFC`, path `0x08AB1B04`; factory `0x0885996C`, run once at start-up from the init list `0x088D2114`; the "vtable word" `0x08A71E34` of part 11 is unwind data). A script starts a proc through **system function 5** (op 0x06 fn 5, `0x08821290`): it stores the index in `0x08AD6DB0` (and script variable 0xB4), and `0x0882A728` starts entry n of the proc table `0x08ABEFC8` (12-byte entries, name pointer first) by name through `0x088D2A24`. Entry 21 is `Bn4Qix` (23/24 the insect match TP/TG). Callers: B05000/B05001/B05100/B05101/B05200/B05201, Yoshida's 50-yen game event (59, 104 or 85): choice preset 0x12 ("play" / "how to play": fn 0x6D), **fn 0x74 the coin picker**, then fn 5 with 21 unless the picker returned 0xFF (cancel).
  - **The coin picker** (fn 0x74: object `0x0885D530`, update `0x0885D9D4`; the count goes to the qix object +0x13C): draws `qix_manual.bin` child 2 (QIXM) every frame through `0x088E6904` from `0x0885C9DC`, one call per line with x, y as immediates and the vertical flag in the stacked argument sp+0x20 (sp+0x1C = 0 hides the line). Options 0-5 wrap; the Japanese keys step left +1, right -1, down +3, up -3; the hand's place per option is a switch at `0x0885D044`; options the player can't afford draw in a second, dim pass. In English it drew vertical Latin: **`asm/qixmenu.asm`** makes it horizontal (question at x 180, six option rows at x 204 from y 100, 18 px apart, hand left of the row; up/down one option, left/right three). Test ISO: `work/s08/probes/qix_iso.py [ja]` (H06000 event 0 <- B05000 event 59, its fn 0x6C made a fade-in), `qix_run.py`, `qix_rd.py`, `qix_poke.py`.

## System text (S08)
Code: `src/boku4/systext.py` (registry, readers, patcher, gate). 33 surfaces, 3,745 texts, 2,580 unique (2026-11-26). `extract --check` proves each one: null round-trip byte-identical, then a grow/shrink stress.
- **Ids** are `CODE:child:item` (3-digit decimals): the child's index in its OFS3 (the file number for AQ) and the text's index in the child. Blank separator items are skipped but keep their index. The code is never letter + 5 digits, so it can't collide with a map id. System texts hash with a salt, so they never share a translation group with a map line (30 SYS14 lines do share).
- **S, strings:** each 0x8000-terminated string of a child is a text, and 0x8001 inside it is a line break the translator may change. Used by diary captions (child 8: 870 non-empty of 930; child 10: 30) and the descriptions in the item, fish and monkeshi submenus. The item submenu has one child with two identical strings.
- **L, line list:** items between 0x8001 (and 0x8000). The list may end with a 0x8001 and no 0x8000 (saveload[3], medal[2], memories[3], qix prompts, sysdata.bin[24][0] and [39]), or with 0x8001 0x8000 (the 0x8000 after a separator is no item), or with a plain 0x8000. Several 0x8000-terminated lists can share a child (basedata[5], submenu_insect[4], sysdata.bin[37]), and the patcher treats every terminator as fixed. **The patcher refuses a replacement holding 0x8000 or 0x8001**, so the item count never changes. Whether the game looks items up by position is not proven; the choice rows (yes/no) and the sumo labels very likely are. Digit lists (ten glyph digits) are lists too.
- **Sumo `.bms` children:** every `musi/*.bin` has its list as a named child (`text.bms` and similar); `viewstate_data.bin` has two. `basedata.bin[13..15]` are byte copies of `sumodata.bin[6..8]`, checked on the disc: the registry (`BASE`) patches both from one id set. `msumo2tx_sys.bin.gzx[7][4]` is the move-bout list.
- **AQ quiz** (`sound/aq/AQ00..81.sgd`, 82 files): after the audio comes a text block, then zero padding to a 16-byte multiple, then a **16-byte footer** `u32 block offset, u32 block offset (again), u32 block size in bytes, "PSTE"`. Proven on all 82 files (the 20-byte footer in the first notes is wrong: its first word is padding or the block's last word). The block holds 8-10 items split by 0x8001/0x8000: the question and three answers (0x8001 rows), then the three character lines (11 files split a line with a 0x8001), then **the answer index**: one cell 0-2 as the last 0x8000 item. It is data, not text: `file_texts` skips it, so it is never translated. A longer block moves nothing else; the patcher rewrites the block, its padding and the footer size, and the file gets longer. The SGXD header holds no size that covers the block.
- **Shared texts:** the fish names appear in `submenu_diary` [7][1], `submenu_fish` [2][35] and `sysdata.bin[24][0]`; digit lists and yes/no rows repeat across many surfaces. One English row covers all of them (same group).
- **Left out:** `submenu_diary.bin.gzx[9]` (150 children with a lone blank cell, no text), the sprite-rectangle children (BTL tables) in the same files, and the surfaces other work owns (the punctuation-form map, EBOOT, qix SJIS).
- **Not proven:** all `build --lang` output has been boot-checked only to the first dialogue; no menu was opened in PPSSPP. Texts longer than the original may overflow their menu (`max_px` in `translation/layout.toml` is unset).

## Map menu lists (S11 part 3)
Missed by the S05 hunts, found when the owner met the untranslated shop in play. A map's **OFS3 child 10** (empty in most maps) is itself an OFS3: window-layout children (records like the name entry's) and one **line list** (0x8001 rows; TURI also has a 0x8000 in the middle). The list is byte-identical in every map of a place, so each surface reads one source map and patches the rest as byte copies (`systext._maplist`). Five lists, 76 texts:

| Code | Child | Maps | What |
|---|---|---|---|
| SHOP | [10][1] | B05xxx (Yoshida's), B06xxx, C05xxx: 11 | the shop: "What will you do?" choice (items 0-2 and 34), buy screen, bottle return, the goods, the "you have" box |
| TURI | [10][2] | 43 fishing-spot maps (B01-B03, B13, C06, C09, C10, D01, D03, D22, E12, F02-F04) | quit fishing yes/no, bait picker, catch counters |
| KIGA | [10][2] | A16xxx: 4 | changing clothes (prompt, yes/no, parts, clothes) and the diary tutorial |
| TAIK | [10][2] | B24xx1: 3 | the drum session prompts |
| HINT | [10][1] | B09xxx, B10xxx: 7 | "equip the bug net with R" (glyph text, not a texture) |

- **How the game reaches them:** the menu code reads list 0xD (the `a0` of the line wrappers below). The shop is system function **0x7B** (op 0x06 fn 0x7B arg 0, only in the shop maps; the table entry at `0x08ABFAD0` is a stub `jr ra`, so the work is in the shop object's update, not that function). Fishing maps all call fn 0x26.
- **Line wrappers:** `0x089024D0` draws one list item horizontally, `0x08902620` vertically; both take a0 = list, a1 = the list's text pointer, a2 = item, a3 = x, t0 = y (and t2 a size word), and call `0x088E6904` with the vertical flag 0 or 1.
- **Shop choice:** `0x0888C360`: box `0x08901CC8` (x1, y1, x2, y2), four vertical lines (items 0, 1, 2, 34), the hand (`0x088F9064`, a3 = x, t0 = y) at x 0xEC - 32 * option, y 25; option = shop object +0x94; keys at `0x0888D930` (left 0x80 = next, right 0x20 = previous; found with a change breakpoint on +0x94). **`asm/shopmenu.asm`** makes it horizontal (rows at x 196, hand left of the row, down/up step). The buy screen and the "you have" box were horizontal already. Seen in PPSSPP on a test ISO (`work/s11/probes/shop_iso.py`: H06000 event 0 <- B05000 event 59 with its choice replaced by the fn 0x7B call, and H06000's empty entry 10 <- B05000's child 10; `shop_keys.py` steps it under the interpreter). **Not seen:** the bottle-return screen (needs bottles in hand).
- **Vertical prompts (S12 part 3, `asm/prompts.asm`):** the other callers of the vertical wrapper, now horizontal: `0x0888ADC0` the first change of clothes (KIGA 000-003; the refusal 004 on day 31), `0x0889A7B0` / `0x0889A908` the drum dance (class `CBonDance`, event text B24201:004), `0x088275D0` the toothbrushing calendar (system function 0x33, A08000:002:00), `0x088956E8` the password choice (function 0x7E, C08000:135:03). System function table: `0x08ABFAD0`, 8 bytes per number (start, update).

## Textures and movies (triage)
- **Formats.** See [textures.md](textures.md) (codec, sprite table, draw calls).
- **Diaries are stored twice.** Each of the 502 diary images exists in `diary_img/` and again, byte for byte, as a gzip member of `diary_n.bin` (271) or `diary_dfi.bin` (231). Patch both copies unless S13 finds which one the game reads.
- **Map backgrounds** (slot 6) are texture atlases with time-of-day variants. Sizes are fixed, and each variant needs the same edit.
  - **S13 survey (A-H, 510 files, 494 unique pictures, BUW tables decoded):** each scene's first variant and the 148 variants with their own layout, at about game size. The variants relight the same pieces; none adds a sign. Under the fansub standard (D-032.4) 11 signs get English (`textures/en/backgrounds.toml`): the G07 door hint, Yoshida's board, its game posters (B05, B07) and croquette board, the post office (B17), the Aoike welcome board and the road's "slow" (D02), the Far Beach board (E11), Kazenoura Shipping (C09), the toothbrushing calendar (A08) and the stairs note (A10). Each sign is in every lighting variant of its scene; matching by normalised cross-correlation (S13 scratch) found the piece in each (a few move to another sprite at night). Night copies of the shop posters are left (too dark to read). What stays as drawn is listed at the top of `backgrounds.toml`.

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
The name-entry screen (new game, after the title) and the save title. Found statically (`boku4 dis`), with memory breakpoints in PPSSPP (they fire only under the interpreter, `[CPU] CPUCore = 0`) and from captures; no game text quoted.
- **`system/nameentry.bin.gzx`** (gzx > OFS3, 8 children): 0 and 1 PIM2 textures; **2 a line list** (0x8001 rows, no 0x8000 at the end), the NENT surface: 0-5 prompts (write your name, class, name, class and name, confirm, carry-over), 6-7 yes/no, 8-9 the two tab labels (katakana, hiragana), 10 "back", 11-12 the class picker keys (digits 1-9, letters A-I), then the keyboard: **13-30 the first page (hiragana), 31-48 the second (katakana)**, each keyboard line as two items (left block, right block) of 5 keys. A full-width space (cell 0x000) is a gap, not a key. Children 3-7 are window layouts (records of id, x, y, w, h, flags; ending 0xFFFF 0xFFFF), not key maps.
- **Key index:** the name is stored as u8 key indices, 0xFF-terminated. Indices go **10 per keyboard line**: both blocks' keys in order, gaps dropped, blanks at the line's end. Class digits 0-8 (9 blank), class letters 10-18 (19 blank), first page 20-109, second page 110-199. The rows are only drawn: the cursor and typing never read the row text (a test build with different rows typed the same indices).
- **Save title:** `0x0889F964` (dst, indices, max) concatenates, per index, the UTF-8 string the pointer array at `0x08AC0658` (200 pointers, one per index) points to. The slots run from `0x08AB2434` to `0x08AB272C` (189 distinct slots, 4 bytes each; several blank indices share one, e.g. 9 and 19), so slot n is **not** at table + 4n. Its two callers (`0x0889D118`, `0x0889D3B0`, the save dialogs) pass **max 4**: a name is at most 4 keys.
- **The typed name on the diary cover is a texture, not text:** `0x08885AB0` draws each name key as a sprite from a 10-column grid (row = index / 10, column = index % 10) through `0x08901E34`, at x 0x85, 0xA4 + 16 n, y 0xBA. The part 3 note about a key table built at load (bss `0x08AB80C0`) was wrong: that address holds unrelated static data. So Latin names on the cover need that texture redrawn (S12), with our key glyphs in the same grid cells.
- **English (D-007.3), done in S08:** `sys-nent.tsv` holds the prompts and the key rows (one character per key, `{G:000}` for a gap; each line keeps the Japanese key count and gap positions, which `lint` checks). The first page holds A-Z, a-z, digits and punctuation; the second the accented letters (Latin-1 and some Latin Extended-A); the game's star, heart and note symbols stay. layout.toml `[system.NENT] keys` makes the build put a KEY marker (0x8080) before each key, so `vwf_key` (asm/vwf.asm) draws the key centred in its fixed 16 px cell while the rest of the screen keeps our proportional font. `build --lang` writes each index's UTF-8 from the same rows where the game's pointer for that index points (`translation.name_slots`, `name_slots_asm` -> build/nameentry/slots.asm, included by `asm/nameentry.asm`; armips reads an `.incbin` even inside a false `.if`, so generated data goes through an `.include`). Checked in PPSSPP: both pages draw on the grid, and A, C, M type indices 20, 22, 32. Not checked yet: a save title in the PSP save dialog.
- **Open:** the cover texture (S12); names stay at 4 letters (D-012.2); the tab label boxes show a thin bar after "ABC" and "Back" (box sized for 4 full-width cells?).

## EBOOT text (S08)
Fixed strings inside the EBOOT image, read from the decrypted static `work/eboot/base.elf` (virtual addresses; `boku4/ebtext.py`). Ids use the system-text format with the code `EBOT`, so `extract`, `script-pack`, `tl-init`, `lint` and the reader treat them as system text (file `translation/<lang>/sys-ebot.tsv`). They never wrap and never get pages.
- **`EBOT:000:n`, six PSP save-dialog strings (UTF-8, NUL-terminated, drawn by the firmware font, so ASCII, Latin-1 and the trademark sign work):** the save title (`0x08AB2378`), the save subtitle format (`0x08AB2398`, `%d`, `%s`, `%d`: slot number, the typed name, the day), the favourites subtitle format (`0x08AB23D4`, one `%d`), then three dialog messages: free up space by deleting other games' data (`0x08AB272C`), not enough free space on the Memory Stick (`0x08AB27EC`, one `%s`: the amount needed), Memory Stick not inserted (`0x08AB2938`). Only strings with a non-ASCII byte are texts: the ASCII identifiers between them (`PLAYTIME`, `%s
%s
%s`, file names, `SaveGame`, `ProcMenu`, ...) are code keys and stay.
- **`EBOT:001:n`, the 19 beetle names (UTF-8):** the pointer table at `0x08AA7384` (19 u32), strings packed from `0x08AB58F0`; table order is the sumo species list with the female rhinoceros beetle as the ninth. The table is the only reference to the strings (a word scan of the image finds no other pointer into `0x08AB58F0`..`0x08AB5A94`), so the build **moves** the English names to our free space and repoints the 19 words (S08 part 5): no byte budget from the Japanese, only a 39-byte sanity cap (`ebtext.MOVED_BUDGET`). Where the names are shown is not seen yet.
- **`EBOT:002:000`, the glyph Yes/No (`0x08AC1B68`):** 7 u16 cells (`Yes`, 0x8001, `No`, 0x8000), encoded like any system text (the charmap).
- **Notation:** a `
` byte is `{n}`; the full-width space (U+3000) and other symbols stay literal; `%d`/`%s` stay literal. Group hashes are salted (`ebot`), so no EBOT text shares a row with another surface.
- **Budget:** a UTF-8 string may use the bytes from its start to the next string's start (the next non-NUL byte after its terminator), minus 1 for the NUL: computed from the image (`ebtext.budget_at`), never typed. The Yes/No budget is its own length, 7 words with the 0x8000. `lint` errors on an overlong string, on `%d`/`%s` in another order or count than the Japanese (the game passes the arguments in order), and on a Yes/No that is not one `{n}` in 7 words.
- **Patch:** `boku4 build --lang` writes `build/ebtext/ebtext.asm` (gitignored): per translated text a `.org <address>` and its bytes, NUL-padded to the full budget so no Japanese tail stays. `asm/ebtext.asm` includes it when it exists (after `nameentry.asm`). Untranslated texts are not written (the game keeps its string), and `--fill id` adds no stubs for them. A build without a language deletes the file. The patch record holds only our bytes.
- **Not text here:** the name-entry slot table (`0x08AB2434`..`0x08AB2728`, see "Name entry"). The first dialog message starts at `0x08AB272C`, just after that table's last slot.
