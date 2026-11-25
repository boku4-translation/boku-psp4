# Text renderer and VWF (S06)

How the EBOOT lays out and draws glyph text, and how `asm/vwf.asm` changes it. All addresses are **virtual addresses** in the static EBOOT at 0x08804000 (research/eboot.md). Found with capstone (dev dependency, BSD-3) on `work/eboot/base.elf`, plus RAM reads at the first dialogue. No game bytes are quoted.

## Objects
- **Text system** (`a0` of the routines below): +0x10 list of text items, +0x1C font descriptor, +0x20 sprite pool, +0x30/+0x34 two parallel u16 tables that map vertical-form cells to horizontal-form cells (and back).
- **Font descriptor:** +0x08/+0x0A cell w/h (16/16), +0x0C cells per row (32), +0x0E rows per page, +0x10 glyph count, +0x18 enabled.
- **Text item** (0x3C bytes, built by 0x088E58A4):

| Offset | Size | Meaning |
|---|---|---|
| +0x04 | u32 | next item |
| +0x08 | u32 | string (u16 cells, research/glyphs.md) |
| +0x0C | u32 | optional animated position source (x, y, ... as s16), copied each frame by 0x088E3910 |
| +0x18 | 4 x u8 | colour RGBA (multiplies the white glyph) |
| +0x1C, +0x1D | u8 | sprite w, h (0 = the cell size) |
| +0x1E | u8 | fixed advance: along a row (horizontal) or between columns (vertical) |
| +0x1F | u8 | line pitch (horizontal) or step down a column (vertical) |
| +0x20, +0x22 | s16 | pen start x, y |
| +0x34 | u8 | **1 = vertical, 0 = horizontal** |
| +0x35 | u8 | hidden |
| +0x36 | u8 | stop at the first newline |
| +0x39 | s8 | cells to reveal (typewriter; negative = all) |

## Layout routines
- `0x088E3800` walks the items each frame and calls **`0x088E30D4` (vertical)** when +0x34 is set, else **`0x088E33A8` (horizontal)**. Both are the same loop with x and y swapped:
  - 0x8000 ends the string; 0x8002 ends the page (the rest is drawn later); 0x8001 returns the pen to the start and steps one line; 0x8008 / 0x8009 switch to / from a second colour (the text system's +0x24).
  - Cell 0x000 (full-width space) only advances the pen.
  - Any other cell: remap (vertical: `0x088E3068`, horizontal: `0x088E333C`, the vertical/horizontal punctuation forms), look up its page and UV (`0x088E2EA0`: page = cell / 1024, u = cell % 32 * 16, v = cell / 32 % 32 * 16), take a sprite from the pool (`0x088E406C`, **pages 0 and 1 only**), write x, y, size, UV and colour, then advance by the fixed +0x1E.
- The engine draws a 1 px dark drop shadow at (+1, +1) under each glyph (visible in captures).
- **The horizontal path works for dialogue as is.** Clearing +0x34 on the dialogue item gives left-to-right rows, newlines become line breaks, and the brackets switch to their horizontal forms.

## Dialogue message
- `0x088E72B0` opens a message's text: obj+0x34 (s16) is a mode. Mode 1 (map dialogue) puts the pen at (454, 14), mode 2 at (64, 14), others at (0, 0). It then creates the item through `0x088E6314` with cell 16x16, extra advance 4 (so a 20 px column pitch), extra line pitch 0, and the vertical flag 1. The item handle is kept at obj+0x30.
- The global `0x08ADC584` points to the message object (research/harness.md), but most game code uses it too, so it is not a renderer-only pointer.

## VWF (`asm/vwf.asm`)
- **Message open:** x = 16, y = 196 for modes 1 and 2, extra advance and extra line pitch = 2 (18 px each), and the item is horizontal.
- **Width table** `vwf_widths` (2,048 bytes, one per cell, made by `boku4 font`): 0 = not ours (keep the fixed advance, so Japanese layout is unchanged everywhere); 1-127 = our glyph's advance; bit 7 = our blank glyph.
- **Hooks in the horizontal routine:**
  - `0x088E34D0` (the remap call): our blank cells advance the pen and skip drawing, so a space costs no sprite.
  - `0x088E3590` (pen x += fixed advance): the advance comes from the table when the cell is ours.
- **Wrapping and paging are offline.** The build inserts 0x8001 and 0x8002 using `src/boku4/vwf.py`, which mirrors this layout. The asm never measures text.
- **Checked in PPSSPP** (2026-11-25, a test table with kana at 9 px and one kana marked blank): rows at y 196, kana packed at 9 px, kanji at 18 px, the blank cell drawn as a gap.

## Dev notes
- **Live RAM patches on a savestate need the interpreter.** Code written through the debugger is ignored by PPSSPP's JIT where a block is already compiled. Run with `[CPU] CPUCore = 0`. Code in our free space can't be tested this way at all: in a savestate made on the original EBOOT that memory belongs to the heap. Boot a built ISO instead (`smoke`, about 60 s).
- With 128 KB of free space, map data loads 0x20000 higher than on the original (the heap starts after our module), for example the first dialogue at 0x08F608CC.

## Open
- The sprite pool size (English pages carry about 3x more glyphs than Japanese ones).
- A backdrop for the English rows. The dark gradient at the right edge is not part of the dialogue: it is there with no dialogue up and missing in other scenes (it belongs to the scene picture). So the game draws dialogue with only the drop shadow, and the English rows get the same. Whether light scenes need a band behind the rows (a second, black-tinted item stretching one of our cells) is for part 2 to judge on captures.
- 0x8002's parameter (seemingly a voice time) and the typewriter speed with longer English text.
- The line-break table in `sysdata.bin[15]`: not read by these routines (it may be used when the game itself breaks lines elsewhere).
