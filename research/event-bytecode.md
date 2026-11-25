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

- In 2,932 of the 3,184 events with text, the count of 0x11 plus 0x1B equals the count of texts. The rest branch.
- **No opcode holds a text's byte offset.** All text references go by pair index, so a text can move if the offset tables move with it. A scan of every argument against every text offset found only scattered coincidences.
- Jump targets (if any) point into the bytecode, which sits before the strings and never moves.

## Text words
- u16 glyph cell indices (research/glyphs.md) and control words:

| Word | Meaning |
|---|---|
| 0x8000 | end |
| 0x8001 | newline (usually followed by 0x000, a full-width space indent) |
| 0x8002 N | page break. The parameter **grows along a string** (e.g. 129, 260, 383), so it looks like the voice-clip time at which the page turns. Extra pages in English need a value here; S06/S07 must test what the game does with it |
| 0x8007, 0x800A | rare (112 and 56 uses), unknown; kept as `{X:8007}` |

- The speaker name is part of the string: `name`, an opening bracket (0x017), the line, a closing bracket (0x018). Thoughts use parentheses (0x019/0x01A).
- **Cells 0x627-0x76F are used** (9,705 words, 228 cells: common kanji such as the yen sign and shop names), but they are blank in `font/def_font.bin`. A second font, `system/sysdata.bin[3]` (two 512x512 4bpp pages, 1,904 drawn cells), covers them. glyphs.tsv does not cover them yet, and they are **not free** for our Latin font. S05/S06 must settle which font the dialogue box draws from.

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
- **Layout fact for S05/S06:** the vertical column does not wrap. A long column runs off the bottom of the screen.
