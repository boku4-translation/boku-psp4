# Event bytecode and map text (S04)

Where the map dialogue lives, how scripts reach it, and how we rewrite it. Findings are ours, from the imported disc. No disc bytes or game sentences are quoted. Code: `src/boku4/events.py` (layout, splice writer), `textcodec.py` (notation), `extract.py` (`extract`, `build --text`).

## Where
- `cdimg/map_gz/M_*.bin.gz`: 607 maps (plus `evver.bin`, not a map), each a gzip of an OFS3 with 12 children.
- **Slot 1** is the event data. 471 maps have one, and 413 of those contain text. Slot 6 is the map's background picture (PIM2), not a font.
- The largest slot 1 is 197,456 bytes. The game reads strings in place from the loaded slot (`smoke` finds the first dialogue at `0x08F408CC`, inside it).

## Slot 1
```
u32 count
count x { u32 event id, u32 size, u32 offset }     offsets from the slot start
events, back to back (4-aligned), sometimes followed by a few bytes of padding
```
- Event ids repeat inside a map (242 maps have duplicates), so **text IDs use the event's table index**, not its id.

## Event
```
u32 k                       always odd (3, 5, 7, ... 97)
u32 offset[k]               relative to the event start; 0 = absent
  [0], [1]                  two small tables read before the script (not decoded; untouched by us)
  [2]                       bytecode
  [3+2i], [4+2i]            pair i: voice-ID offset, text offset
```
- **Order inside an event:** header, tables, bytecode, then the strings in pair order. Everything is 4-aligned.
- **Voice ID:** 12 bytes of ASCII plus NUL padding (`DDDDDD_NN`), directly before the text. 9,941 pairs set the voice offset. Another 6,509 texts have an ID in front with the offset left 0, so the 12 bytes before a text are kept as they are.
- **Terminator:** a text ends with 0x8000. Voiced texts (the 9,941 with a voice offset) end with 0x8000 0x8000.
- **Trailing data:** 11 events (the `I40xxx` maps) have extra voice IDs after their last text. They are kept as is.

## Bytecode
- Records are `u8 opcode, u8 length` in u16 words, header included, then arguments. **The length is fixed per opcode** (49 opcodes, table in `events.OP_WORDS`). Every script ends with 0x18 (length 1).
- Arguments are u16/u32 values. The high word 0x63 seems to mark a variable reference (for example 0x11 with N = 0x00630003).
- **Known meanings:**

| Op | Words | Meaning |
|---|---|---|
| 0x11 | 6 | show text N: args u32 0, u32 N (the pair index), u16 1. 5,650 calls |
| 0x1B | 1 | show the next text in sequence. Usually right after 0x10 (5 words, which looks like speaker/animation setup) |
| 0x18 | 1 | end of script |
| 0x1D | 2 | a mode flag, set to 1 before dialogue and to 0 after (seen around text) |
| 0x24 | 3 | **choice list** (S08): u8 preset, u8 0, u8 pair, u8 flag. 250 calls, 24 distinct texts (none also used as plain dialogue; none in `sysdata.bin[14]`) |

- In 2,932 of the 3,184 events with text, the count of 0x11 plus 0x1B equals the count of texts. The rest branch.
- **No opcode holds a text's byte offset.** All text references go by pair index, so a text can move if the offset tables move with it. A scan of every argument against every text offset found only scattered coincidences.
- Jump targets (if any) point into the bytecode, which sits before the strings and never moves.

## Choices (S08)
Found from the script interpreter's handler table at `0x08ABF94C` (virtual address; one handler per opcode, entry 0x24 = `0x0881C310`). Code: `events.choices`.
- The handler opens the text through the message system, then calls `0x088DD484` (choice object at `0x08ADC55C`, string, preset, flag). When the player picks, it stores the cursor (choice object +0x1C) in **script variable 0xB4** (`0x08815990`); the following op 0x05 records compare var 0xB4 with 0, 1, 2.
- **The text is a row list:** 0x8001-separated rows, first the prompt rows (if any), then one row per option. Japanese indents option rows with full-width spaces when a prompt is present.
- **The preset** indexes a 20-byte table at `0x08AC1984` (EBOOT data, entries 0-2 and 9-20 used): s16 box x, y, w, h, two more s16 (the cursor's column?) and a pitch (16 or 20), then bytes: +0x10 **option count**, +0x11 default cursor, +0x12 a row index for the cursor. So the option count and the box size come from the EBOOT, not from the text. Every use checked: rows = prompt rows + the preset's option count.
- Japanese boxes are tall and narrow (for example 95 x 231 px): vertical columns, right to left. The choice object (pointer at `0x08ADC55C`; +0x10 string, +0x1C cursor, +0x50 preset) draws its text through **one of five builders**: `0x088DD9D0` (no prompt: the whole text as one item), `0x088DDADC`, `0x088DDE94` and `0x088DD6E4` (one prompt row: row 0 through the line-picking `0x088E6A8C`, one column right of the options item), `0x088DDC60` (three prompt rows, three columns), then the options item (the rest, through `0x088E6314`, starting after the prompt rows via `0x088E6D4C`). Seen: preset 15 and 19 (flag 0 or 1) and 17 run a one-prompt builder, 16 the three-prompt one, 14 the no-prompt one. Preset fields as the builders read them: s16 box x, y, w, h (box drawn by `0x088DD564`), text x, text y (the options item's first column), extra advance, extra pitch; then u8 option count, default, cursor column offset (+0x12), cursor indent in cells (+0x13). The cursor (`0x088DD648`) is a pointing-hand sprite; input (`0x088DE200`): right (0x20) = previous option, left (0x80) = next, cross cancels.
- In the English build without a fix the choice draws as vertical Latin columns (seen in PPSSPP, S08 part 5). **`asm/choice.asm`** swaps the axes: every item horizontal at the options item's x with the prompt rows above, the cursor at row (cursor + column offset), left of the row, up/down added to the keys, and English boxes in the preset table (320 px wide from x 80, one 18 px row per text row, bottom at y 180). Two measured offsets: rows draw 5 px below the given y, a prompt row 4 px lower again (three-prompt builder: rows 0 and 1 another 4 and 2). `lint` checks each row against `[choice] max_px` (280). The hand still points down (its texture is S12's: a right-pointing hand would suit rows).
- **Test ISO trick** (work/s08/probes/choice_iso.py, scratch): replace op 0x10 at H06000 event 0 +0x138 (the first text's setup, 5 words) with op 0x24 (preset, 0, pair 0, flag) plus op 0x1D 1, and give pair 0 a choice text; the opening then shows the choice about 40 s after boot. The script stalls after the choice (the next 0x1B has no text set up), which is fine for a capture.
- The flag byte (+0x1E on the choice object) is not decoded (0 or 1; not tied to the prompt).
- **For translators:** keep the row count exactly (`{n}` between rows): prompt rows, then the options in the same order. `lint` checks this.

## Text words
- u16 glyph cell indices (research/glyphs.md) and control words:

| Word | Meaning |
|---|---|
| 0x8000 | end |
| 0x8001 | newline (usually followed by 0x000, a full-width space indent) |
| 0x8002 N | page break; N = how long the page stays up in timed (voiced) mode, in 1/60 s (research/renderer.md, "Page timing") |
| 0x8007, 0x800A | runtime number fields (112 and 56 uses, all unvoiced, in two C05000 events: "tickets left: N"); see research/text-effects.md |

- The speaker name is part of the string: `name`, an opening bracket (0x017), the line, a closing bracket (0x018). Thoughts use parentheses (0x019/0x01A).
- **Cells 0x627-0x76F are used** (9,705 words, 228 cells: common kanji such as the yen sign and shop names), but they are blank in `font/def_font.bin`. A second font, `system/sysdata.bin[3]` (two 512x512 4bpp pages, 1,904 drawn cells), covers them. glyphs.tsv covers them (cells 0x000-0x770), and they are **not free** for our Latin font unless the charmap picks them (research/glyphs.md, "Our Latin cells"). The dialogue box draws from `sysdata.bin[3]`.

## Text table (`boku4 extract`)
- `work/text/ja.tsv` (game text: never committed). Columns: `id` (`map:event:pair`, e.g. `H06000:000:00`), `hash` (content hash of the body for dedup), `voice`, `text`.
- **22,373 texts, 3,869 unique** (S03's heuristic scan reported 23,845 strings and 4,298 unique because it misread headers and parameters).
- **Notation** (`textcodec`, lossless): a labeled character; `{G:hex}` for unlabeled or higher-duplicate cells; `{n}`; `{p:N}`; `{X:hex}`. When cells share a label, only the lowest cell (the one dialogue uses) is written as a bare character.

## Writer (`events.rewrite_slot`)
- A splice. Only a text's body (the words before its first 0x8000) is replaced. Code, voice IDs, terminators, padding and trailing data are copied.
- A change in length is padded to a multiple of 4 with one zero word after the terminator. Every later offset (event sub-table, slot table) moves by the same amount.
- No edits means the same bytes. Builds always start from the original disc, so padding left by an edit never piles up.

## Verification (S04 gates)
- **Null round-trip:** `boku4 extract --check` re-encodes all 22,373 texts from the TSV and splices them back. 471/471 slots are byte-identical. `build --null --text work/text/ja.tsv` gives the original ISO's SHA-256.
- **Stress:** the same check grows every text by 1-40 random words. Re-parsing gives the new bodies, with code, voice IDs and terminators unchanged. Shrinking back gives the original parse.
- **In game:** `H06000:000:00` (the first dialogue) grew by a third line (+12 words). `smoke --advance 3` shows it at `0x08F408CC` with the extra column drawn. The next three strings, now 24 bytes later in RAM, display correctly, and their RAM decode matches the table.
- **Layout fact:** the vertical column does not wrap. A long column runs off the bottom of the screen. English is laid out horizontally instead (research/renderer.md).
