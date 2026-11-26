# Glyphs and text encoding (S03)

How the game stores text and how `translation/glyphs.tsv` was made. Findings are ours, from the imported disc. No disc bytes or game sentences are quoted. Code: `src/boku4/font.py`, `glyphocr.py`, `textscan.py`.

## Font atlas: `cdimg/font/def_font.bin`
- An OFS3 (type 1) with two children, each a PIM2 picture:
  - 512x512, 4bpp, one mipmap, 16-entry CLUT.
  - **Swizzled**: the image is stored as 16-byte x 8-row blocks, row-major (`font.unswizzle`). Low nibble = left pixel.
  - CLUT entry n is white with alpha n*0x11, so the pixel value is the ink level (0 = empty).
- **Cells are 16x16, 32 per row, 1024 per page.** Page p holds glyphs p*1024 to p*1024+1023.
- Cells 0x000-0x624 are drawn (0x000 is the full-width space); 0x625-0x7FF are blank in this file.
- **Correction (S04):** they are not free. Map text uses 228 cells in 0x627-0x76F, which are drawn in a second font, `system/sysdata.bin[3]` (research/event-bytecode.md).

## Second font: `cdimg/system/sysdata.bin[3]` (S05)
- Same format as def_font.bin: an OFS3 of two 512x512 4bpp swizzled PIM2 pages, the same cell grid.
- **Drawn cells: 0x000-0x770 (1,904).** 0x771-0x7FF (143 cells) are blank in both fonts.
- **Same character at every shared index.** All 1,572 cells drawn in both fonts were compared. Most are near pixel-identical; the 214 that correlate below 0.9 are the same character drawn at a different offset or weight (checked by eye on the 51 worst, among them the vertical punctuation 0x001/0x002 and the full-width Latin). So the S03 labels carry over unchanged.
- **0x625-0x770 (332 cells) exist only here:** one kana, a TM sign, stars, a heart, a music note, a triangle, the double corner brackets (U+300E/U+300F), a wave dash and about 320 kanji. Labeled by vision in S05. The 228 that map text uses were proofread in context (two snippets each) and all read correctly, except 0x703: drawn like U+6F2C but the context needs U+6F70, so it is labeled U+6F70 (likely).
- **The dialogue draws from this font**, since its text uses cells that only this font has. Where def_font.bin is still used (menus? the name entry?) is open for S06/S08.
- For S06: an English build no longer needs most kanji, so the Latin font can take any cells, not only the 143 blank ones.

## Glyph order
| Range | Content |
|---|---|
| 0x000-0x033 | Shift-JIS punctuation and symbols, many in **vertical form** (see below) |
| 0x034-0x071 | full-width digits, A-Z, a-z |
| 0x072-0x116 | hiragana, katakana (no archaic wi/we) |
| 0x117-0x5D6 | kanji (numerals first, then roughly by frequency/theme), plus a few symbol cells |
| 0x5C2-0x5D6 | multi-cell words: "SELECT", a dashed rule, two button pictograms, "memory stick" with a TM sign |
| 0x5D7-0x624 | horizontal-form punctuation, more kanji, small kana again (0x60F-0x624) |

- Some characters exist twice: horizontal and vertical punctuation pairs, two sets of small kana, and two kanji drawn identically at two indices each (0x17F/0x4B3 and 0x3B2/0x51F). Lint and the reinserter must not assume one index per character.

## Text encoding
- Text is u16 little-endian glyph indices: **index = cell number**.
- Control words: 0x8000 ends a string, 0x8001 is a newline, 0x8002 is a page break **followed by one parameter word** (meaning unknown; S04).
- A string in the event data is preceded by a header; dialogue strings have an ASCII voice-clip ID such as `013000_18` just before them (S14).
- A newline is usually followed by 0x000 (a full-width space indent).
- **Dialogue is set vertically**, right to left. This is why 0x001/0x002 (comma and full stop) sit in the top-right of their cells and why the brackets and parentheses at 0x015-0x01A are drawn as vertical forms. glyphs.tsv labels them by their logical character (the opening quote bracket, not its vertical form). English needs horizontal layout: S05/S06 must decide how (a horizontal box, or rotated Latin).

## How the table was made
1. **Sheets:** `boku4 render-font` writes labeled sheets (game pixels, `work/` only).
2. **Template OCR** (`render-font --ocr`): every JIS X 0208 character rendered with Windows GDI (MS Gothic, Yu Gothic), scale-normalised and matched by correlation, with a penalty for JIS level-2 kanji. About half right on kanji, so it was a hint only.
3. **Vision labels:** four Opus labelers, 128 glyphs per sheet at 4x, each with sure/likely/unsure.
4. **Decode cross-check:** `textscan` pulls 23,845 candidate strings (4,298 unique) out of the 608 maps' event slot and decodes them with the table. Four Opus proofreaders read all of it for look-alike errors. Every error they found was a whole-glyph mislabel, and all four agreed:
   - U+4EBA/U+5165 ("person"/"enter") swapped
   - U+672B/U+672A ("end"/"not yet") swapped
   - U+76C6 (the Bon festival), U+621A (relative) and U+74A7 (perfect), labeled as their look-alikes U+76CA, U+5A01 and U+58C1
   - 0x00D is the vertical long-vowel mark U+30FC, not a bar
   - 0x5E9 is the kanji numeral U+3007
   Glyphs whose decoded context reads correctly are marked `checked`.
5. **Shift-JIS cross-check:** the minigame `subgame/bn4qix.prx` has 56 Shift-JIS sentences (its own manual). 54 of their 58 kanji are in the table. The 4 missing ones (U+5883 U+6613 U+9663 U+9818) appear nowhere in the main font, which fits the minigame using its own font.

## Result
- S05 added the 332 cells above (267 checked in total now, 1,905 cells labeled, 5 unsure).
- S03: 1,573 drawn glyphs: 40 checked, 1,466 sure, 62 likely, 5 unsure. **99.68% labeled** (unsure counted as unlabeled).
- The 5 unsure (0x00A, 0x248, 0x3E9, 0x43D, 0x462) are not used in any decoded map string.
- 1,236 of the glyphs appear in map text. The other 337 are only checked by eye; system text and menus (S05/S08) will check more of them.
- The owner ruled (D-006) that the table is committed. It is the only file allowed to contain CJK.

## Our Latin cells (S06, S07)
Which cells `boku4 font --inject` overwrites with our glyphs, in both `font/def_font.bin` and `sysdata.bin[3]`. The map is `font/charmap.tsv`; the policy is in its header and `latinfont.build_charmap`.
- **0x034-0x071:** `0-9A-Za-z` take the game's own full-width Latin cells (redrawn as our proportional glyphs).
- **0x771-0x7FF:** 143 cells that are blank in both fonts take the rest, in code-point order.
- **121 kanji cells** (0x117-0x770, never 0x5C2-0x5D6, the multi-cell words) take what is left: the least-used cells first. Since S07 the usage counts map dialogue, system events and a scan of every other glyph-text surface (`latinfont.surface_usage`: menus, diaries, minigames, AQ quiz), and all 121 chosen cells have **zero** uses on all of them. (S06 counted map text only; 47 of its picks were used in menus, diaries or the quiz.)
- Japanese text that stays Japanese can therefore never show one of our glyphs, as long as the charmap is regenerated with `boku4 font --charmap` after a new surface is added.
- `widths.bin` (one byte per cell, research/renderer.md) marks exactly these cells; every other cell keeps the game's fixed advance.
