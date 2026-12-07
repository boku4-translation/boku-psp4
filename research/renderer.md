# Text renderer and VWF (S06)

How the EBOOT lays out and draws glyph text, and how `asm/vwf.asm` changes it. All addresses are **virtual addresses** in the static EBOOT at 0x08804000 (research/eboot.md). Found with capstone (dev dependency, BSD-3) on `work/eboot/base.elf`, plus RAM reads at the first dialogue. No game bytes are quoted.

## Objects
- **Text system** (`a0` of the routines below): +0x10 list of text items, +0x1C font descriptor, +0x20 sprite pool, +0x30/+0x34 two parallel u16 lists that map vertical-form cells to horizontal-form cells. **Both come from `sysdata.bin[15]`** (S08): 33 vertical-form punctuation and small-kana cells, 0x8002, the 33 horizontal forms in the same order, 0x8000. The horizontal remap `0x088E333C` scans +0x34 for the cell (stopping at 0x8000-0x8002) and returns the same index in +0x30. Found with a memory-read breakpoint in PPSSPP: it fires every frame from the layout call at `0x088E34D8`. surfaces.tsv's old "line-break table" guess was wrong. **None of our Latin cells are in the lists** (checked against `font/charmap.tsv`), so English needs no change; a Japanese cell kept with `{G:..}` still gets its horizontal form.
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
- The engine draws a drop shadow under each glyph: the same sprite at (+1, +1), black, alpha 0xC0 x the texel alpha (measured to the pixel by `boku4 vwf-check`).
- **The horizontal path works for dialogue as is.** Clearing +0x34 on the dialogue item gives left-to-right rows, newlines become line breaks, and the brackets switch to their horizontal forms.

- **Pool limit:** 256 sprites per font page in one screen. The controls help drew 278 cells of page 0 (letters, the rule's dash cells, the arrow), so 22 letters were missing; its rule is now hyphens, which are on page 1 (S12 part 2).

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
- **Draw order:** each glyph is drawn as its shadow sprite and then the glyph sprite, glyph after glyph (not all shadows first). `vwf.draw` mirrors this, and `boku4 vwf-check` confirms it to the pixel.

## Dialogue font style (owner pick "Row 3", 2026-11-25)
- Small Latin glyphs with only the engine shadow were hard to read on bright scenes and small screens. The owner compared mock-ups (shadow, outline, band, bold, a grey-level redraw) and picked bold + outline with softened edges.
- `boku4 font --inject` rewrites both palettes of `sysdata.bin[3]` as 11 white alpha steps (the game's own ramp, resampled) and 4 black steps (alpha 0x40/0x80/0xC0/0xFF), and remaps every Japanese texel to the nearest white step. Our glyphs are shifted 1 px right in their cells, made bold (the added column at 65%, never closing a 1 px gap), and outlined: black 0xFF on edges, 0x80 at corners. Advance = drawn width + 2. Code: `latinfont.outlined`, `latinfont.inject_dialogue`.
- The outline is clipped where a glyph touches the cell's top or bottom row (54 accented capitals, 42 descenders).
- `widths.bin` is shared by every horizontal text item, so plain glyphs in `def_font.bin` (menus) would also get the +2 advance. Dark text on light panels avoids this with plain twins (D-013.1, next section).

## Plain twins for dark text (S08 part 7)
- Menus draw from the same dialogue font (`sysdata.bin[3]`, pages 0-1) with the item colour multiplying the white texels. In a dark colour on a light panel (eraser bios, names) our bold fill turns black and merges with the baked black outline: a blob (owner, 2026-11-26: "skip bold ... no internal shading, just anti-aliasing").
- The sprite pool keeps one list per (layer, page) (`0x088E3DB8`: lists at pool +0x0C/+0x94, index layer x 2 + page; free lists +0x11C), each drawn with its page's palette, so a per-colour palette would mean restructuring the pool. Instead every inked printable-ASCII character (and the most used others while cells last: 110 cells no Japanese text uses, `font/twins.tsv`) gets a **plain twin cell**: the source glyph 1 px in, white steps only, no bold, no outline, plus pixel-art smoothing (an empty texel in the corner of a diagonal step gets 40% of its weaker neighbour; inner right-angle corners stay square). Code: `latinfont.build_twins`, `plain_cell`, `smoothed`.
- `asm/vwf.asm`: when the item colour (+0x18) has R + G + B < 0x180 (`DARK_SUM`), `vwf_pre` draws the twin (`vwf_twins`, 2048 u16 from `build/font/twins.bin`), and `vwf_advance`, `vwf_centre` and `@vwf_cellw` measure it (twins have the plain advance in `widths.bin`). Light text (dialogue, white titles) is unchanged.
- The build wraps a surface with the twin widths when its layout.toml section has `plain = true` (`Layout.widths_for`); without it the wrap uses the wider bold widths (safe, but lines break early). Seen in PPSSPP on the eraser bios and names, 2026-11-26.

## Drop shadows (S12 part 3)
- Many menus draw a text twice: black with alpha 0xC0 at (+1, +1), then the real colour. Black is dark text, so it drew our plain twins, and the pool draws the twins' page after the light glyphs' page: the shadow lay over the white text (the eraser-sumo names, "Small Carrier", were unreadable; seen in PPSSPP).
- `vwf_shadow` (`asm/vwf.asm`): an item whose colour is exactly black with alpha 0xC0 counts as light text, so the shadow uses the same glyphs, page and advances as the text above it and stays under it. The shadow is kept (D-008.1); dark text on light panels keeps its twins (D-013.1).

## Horizontal shade (`asm/shade.asm`, D-008.2)
The dark band at the right edge in dialogue scenes is drawn by the dialogue system, not by the scene picture. Found with a PPSSPP GE frame dump (`gpu.record.dump`) and a write breakpoint on the display list (2026-11-25).
- **Dispatch `0x088E4928`** (called from the message loop at `0x088E7960` every frame, a0 = msg obj+0x10): nothing when the object is off (+0x22 = 0); style +0x21 = 1 jumps to `0x088E42E8` (right edge), = 2 to `0x088E40F0` (left edge, sprite from 0 to 0x30 + 16n). Object: +0x04 GE context, +0x08..+0x0B colour RGBA (black, alpha 0x99 in the opening scene), +0x20 a count `n`. (The word `0x08A8128C` also holds `0x088E42E8`, but it is not how the method is reached.)
- **Geometry**, untextured, through mode, s16 positions: a sprite from x0 = `0x1B0 - 16*n` to 480, y 0 to 272, in the colour; then two triangles from x0 - 24 to x0 whose left vertices have alpha 0x01 (a 24 px soft edge). With n = 1, x0 = 416.
- **Palettes:** each dialogue font page (`sysdata.bin[3]`, PIM2 0 and 1) has its own 16-entry CLUT, and the game uses it as stored: recolouring entry 15 of page 0 and page 1 recoloured exactly the Latin cells on each page in PPSSPP. So glyph cells can carry dark texels (an outline) at no sprite cost.

Our replacement:
- Both shade styles jump to our method instead (the `j` at `0x088E4950` and `0x088E4958`). It draws the object's colour as a full-width band from y 188 to the screen bottom, with a 20 px soft edge above it, using the game's own helpers. The game still decides when the shade is drawn.

## Dev notes
- **Live RAM patches on a savestate need the interpreter.** Code written through the debugger is ignored by PPSSPP's JIT where a block is already compiled. Run with `[CPU] CPUCore = 0`. Code in our free space can't be tested this way at all: in a savestate made on the original EBOOT that memory belongs to the heap. Boot a built ISO instead (`smoke`, about 60 s).
- With our free space (640 KB, research/eboot.md), map data loads higher than on the original, because the heap starts after our module. Addresses read from RAM on the original build (for example the first dialogue at 0x08F408CC) do not hold on ours: measure them again on the build you test.

## Page timing (S07)
Found statically (`boku4 dis`) and checked by polling the message object in PPSSPP (no input, then a press every 3 s), 2026-11-26.
- **Message object** (`0x08ADC584` →): +0x20 current page start, +0x24 next page start (0 on the last page), +0x28 u16 tick counter, +0x2A u16 page time in ticks, +0x2C flags, +0x3A "message active", +0x3B "finished" (set by `0x088E6F84`), +0x3C typewriter state.
- **Flags +0x2C:** 0x01 timed (auto-advance), 0x02 more pages follow, 0x08 opened in mode 2, 0x10 last-page time running. The open routine `0x088E79D4` (a2 = 1 at all but one call site) sets 0x01 for a2 = 1.
- **Page parse `0x088E7680`** (from open and from page turn `0x088E7754`): scans the page to 0x8000, or to **0x8002 N / 0x800B N**. Page time = N / speed ticks (speed = float 2.0 at `0x08AC17A0`), 0 for N < 0 or the last page. Returns the next page start (N's word + 2) or 0.
- **Tick `0x088E7808`** (every frame from the message loop `0x088E78F0`): only when flag 0x01 is set. With 0x02: counter += 1, and at the page time it turns the page. With 0x10: counter += 1, and at the page time it clears 0x10. The game logic runs 30 ticks a second, so **N is in 1/60 s**: the opening's 129, 260 and 383 (three different strings, one 0x8002 each) gave 64, 130 and 191 ticks.
- **The last page has no time.** The event script's voice-end wait (`0x0881F768`) closes the message when the voice has ended (`0x089095D0` on the sound object `0x08ADD8F4`) and `0x088E6F98` says the last page is up (flag 0x02 clear). So a voiced string with no 0x8002 stays up exactly as long as its clip.
- **A button press switches the message to manual:** flag 0x01 is cleared, and from then on each press turns a page or ends the string, as for unvoiced lines.
- **What N values do:** 0 turns the page on the next tick in timed mode (the page flashes); a negative N acts as 0; equal or growing values are just per-page times (the Japanese values are not cumulative: 1,274 of 5,039 strings with 0x8002 have falling values). In manual mode N is ignored. Unvoiced lines use 120 in most places.
- `0x088E73AC` computes (12 n + 60) / speed / 3 ticks (2 n + 10) from a cell count, but nothing calls it.

**English (`asm/pagetime.asm`):** each page's time becomes max(N / speed, 30 + 1.5 n ticks) for its n cells (about 20 characters a second plus 1 s), and the script's voice-end wait also waits for the last page's minimum (flag 0x10). So a long English page outlasts a short clip, and a press still skips. `vwf.wrap` writes N = 0, which now means "time from length". Checked in PPSSPP on 13 multi-page strings in the voiced opening: full pages (187 cells) got 310 ticks, the last pages waited for their minimum after the voice ended, and presses still turned pages.

## Cell borders (S08)
A glyph sprite covers its whole 16x16 cell. When the GPU samples past the edge, it reads the next cell of the atlas: on PPSSPP with upscaling and bilinear filtering, the outermost sub-pixel of the sprite blends in the neighbour's edge texel. With the Japanese 16 px grid that falls on the next glyph. With our proportional advance it sits alone, 5-10 px after the last glyph of a line, as a thin bar (or a faint dash under a glyph from the cell below). Seen after the diary captions and the name-entry tab labels.
- **Fix (`latinfont.placed`, `latinfont.clear_borders`):** our cells keep column 0 and 15 empty (plain glyphs move 1 px right, dialogue glyphs 2 px so the outline clears column 0), and every Japanese neighbour of our cells loses the edge row or column facing ours (85 cells to the right, 112 below; only Japanese text left in the English build shows them, one texel thinner at that edge). Checked in PPSSPP on the day-1 diary caption (bar and dashes gone).
- **Between our own cells** the same happens vertically: a plain twin under one whose ink reaches the shared edge got a dash (S12: "j" over "p" in red diary text). `latinfont._stack_clear` places the twins so that never happens (test in tests/test_font.py).
- **Left:** our own cells that sit above or below each other still meet where accented capitals use row 0 (ÀÁÂ... under another of ours) or descenders use row 15 (_|µ¸Çç...). These are rare characters; a charmap pass that keeps them off stacked cells would close it.

## Typewriter
- Timed messages appear all at once (+0x3C = 0). In manual mode the page is revealed by the state machine `0x088E7134`, with a 6-byte entry per state in the table at `0x08AC1B84` (state 1 normal, state 2 after a press): cells per step, ticks between steps, and extra pauses after cell 0x012, after 0x8001 and after cells 0x001-0x002.
- State 1 reveals one cell a tick (30 cells a second), so a full English page takes about 6 s; state 2 reveals two a tick. English pacing (characters per second rather than per cell) is a later-release item.

## Open
- The sprite pool size (English pages carry about 3x more glyphs than Japanese ones).

The shade is settled by D-008.2: the band appears exactly when the game shows its shade, whatever sets `n` (+0x20).

## Menu text (S08)
Seen in PPSSPP on the English build (the diary's help box, `DIAL:002`):
- Menu line lists are drawn by the same horizontal routine, so our Latin cells, `widths.bin` and the outline style work in menus as they are. The box holds 4 lines.
- **Menu lines sit at fixed x positions set for the Japanese.** The menu code passes each line's x and y as immediates at the call site (for example the diary help, `0x0887DDF0` onward: `addiu t0, zero, x`), through the by-index wrapper `0x088E6854` → `0x088E6790` → `0x088E5178` (item builder: x → +0x20, y → +0x22) or the line-picking `0x088E6904`. Nothing measures text at runtime; the diary help lines sit at x = 248 - 8 n for n Japanese cells (a 16 px advance), so English lines sat off-centre (S08 part 3's "cell count" note was this).
- **Centring (S08, `vwf_centre` in asm/vwf.asm):** the build puts a marker word `0x8040 + n` (n = the longest Japanese line in cells, under 64) before every line of a text whose surface or child is listed in layout.toml `[system.<CODE>] centre`. The horizontal layout hook meets the marker as a cell, measures the line up to the next 0x8000-0x8002 with `widths.bin` (other cells the item's fixed advance, control words nothing), moves the pen right by (n x advance - width) / 2 and draws nothing. The vertical routine and every other reader see a cell past the font's glyph count, which `0x088E2EA0` rejects: it is skipped without moving the pen. No game text uses control words above 0x8002 (system text checked, map text too). Checked in PPSSPP on the diary help (DIAL child 2), 2026-11-26.
- **Description boxes (item guide, fishing gear; `asm/menus.asm`):** opened through `0x088E6314` with x 32, y 204 and 20 px rows (extra pitch 4), so two rows of 416 px. A third of the English descriptions need three rows, so the rows move to a 14 px pitch from y 202 (`0x0886E078`/`0x0886E09C` item, `0x088740A0`/`0x088740BC` fish); three rows end inside the frame (PPSSPP, S08 part 6). The Monster Eraser bio is another call: x 142 (`0x08866C8C`), y 96 (`0x08866C90`), extra pitch 2 (`0x08866CA0`), five rows of 8 Japanese cells in the yellow pane (x 136-278, y 88-192; the game's text has a break every 8 cells). It is drawn dark, so in plain twins; English rows move to x 140, y 89, 17 px apart (`asm/menus.asm`), `max_px` 136, up to 6 rows (S08 part 7, PPSSPP).
- **Pieces at fixed x:** some menu phrases are several texts, each drawn at an x fixed for its Japanese characters (in the fishing menu the two-kanji "catch log" title is 2 texts, FISH:034:001-002, and "(within 24 hours)" is 5, FISH:034:005-009). English writes the phrase in one text and `{empty}` in the rest (docs/translation-format.md).
- **Diary captions (DIAC/DIAS):** horizontal, left-aligned at x 232 under the picture, rows 14 px apart; four rows end above the paper's lower edge. The page's light overlay is drawn over the text from about x 450 (a glyph there looks grey and speckled), so `max_px` is 218 (S08 part 6, a test ISO with DIAC:629:000 on day 1). The date line above ("8/1") is built by code: its month digit and slash are not our outlined cells (thin, plain), only the day digit is. Open.
- **Windows and title tabs (S08 part 11):** the green menu windows are drawn by code from two lists in EBOOT data: frame pieces, 10 bytes each (s16 sprite id from the menu's frame atlas, x, y, w, h; -1 = the sprite's own size; ended by id -1), and the dark translucent fill, 8 bytes each (s16 x, y, w, h; ended by x -1). Fishing gear: pieces `0x08AA1D4C` (drawn by `0x088716E8` from an index: 0 main window + tab, 16, 28, 40, 49 the others), fill `0x08AA1CAC` (`0x088714DC`, indices 0, 4, 8, 12, 14). Settings: pieces `0x08AA0A98` (`0x08863378`), fill `0x08AA0A58` (`0x088631A8`). The tab is sized for the Japanese title and the window's top edge (and its fill strip) starts where the tab ends, so widening a tab moves its right corners and edge, widens its top/bottom edges and fill, and starts the window's top edge and strip later (`asm/menus.asm`). Found by searching the data for corner pairs `(7, x, y, -1, -1), (8, x', y, -1, -1)` after a PPSSPP capture gave the tab's pixel box.
- **Medals grid:** the nine labels are drawn by `0x089024D0` (wrapper over `0x088E6904`) with x as an immediate at each call site (`0x08889D90`...; columns x 32, 176, 320; cells 144 px).
- **Savestates go stale across builds:** a state holds the loaded disc index, so after a rebuild that moves files it loads wrong data (a black desk screen). Make test states on the same ISO that is tested.
