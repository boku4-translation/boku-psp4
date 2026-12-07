# Text effects (inventory)

Every control code or render path that changes how text looks or moves. The rule (CLAUDE.md, "Visual fidelity"): each effect gets an English equivalent, or a DECISIONS ruling that drops it. Status values: `found`, `mapped` (the English build reproduces it), `ruled` (a DECISIONS entry), `open`.

Reference captures of the Japanese effects go in `work/style-ref/`. It is local only (game pixels: never committed, not in the repo), so a fresh checkout does not have it.

## Translation tags
The inline tags a translator writes in `translation/<lang>/*.tsv` (format: [docs/translation-format.md](../docs/translation-format.md)). `textcodec` turns them into control words, and `lint` checks that the English keeps every effect the Japanese line has, or carries a `# EFFECT` note.

| Tag | Words | Meaning |
|---|---|---|
| `{color}`...`{/color}` | 0x8008 ... 0x8009 | the text system's second colour (+0x24) |
| `{num:5E}` | 0x800A, var, 0x8007, 0x8007 | a runtime number field showing variable 0x5E (see below) |
| `{G:hex}` | a cell | a raw glyph cell (a Japanese glyph kept on purpose) |
| `{X:hex}` | any control word | any other control word, kept as is |

## Inventory
| Effect | Where | Found | How English reproduces it | Status |
|---|---|---|---|---|
| Second colour (0x8008/0x8009) | layout routines `0x088E30D4`/`0x088E33A8` switch the item colour to the text system's +0x24 | S06 (renderer.md) | `{color}` tags; the horizontal routine handles them unchanged. **No map text uses them** (S07 count: 0 of 22,373); no system text uses them either (S13: no row needs a `{color}` tag). The game leaves +0x24 at pure red; **`asm/pencil.asm` makes the horizontal routine draw it pencil grey (0x606060)** for the diary's drawing lines (D-030). The vertical routine keeps +0x24 | done (S13) |
| Number fields (0x800A var 0x8007 0x8007) | 56 fields in two C05000 events, all unvoiced ("tickets left: N"). At message open `0x088E6DC0` (entry `0x088E6F04`, called by the text and choice handlers) reads the byte variable (game state +0x9978 + var) and writes up to 3 digit cells over the field's first 3 words, 0x8007 for leading zeros (no advance) | S07, decoded S08 | one tag `{num:var}`; `asm/numbers.asm` points the routine at the digit table `0x08AC1B90` (cells 0x034-0x03D, our Latin digits) instead of the kanji numerals `0x08AC1BA4`; `vwf` reserves 3 widest digits | checked in PPSSPP (S08 part 5): Arabic digits drawn, leading-zero slots take no space |
| Page timing (0x8002 N) | every voiced multi-page string | S07 (renderer.md, "Page timing") | `asm/pagetime.asm`: a reading minimum per page; a press still skips | mapped |
| Typewriter reveal | manual (button) messages; per-state rates at `0x08AC1B84`; extra pauses after cell 0x012, newlines and cells 0x001-0x002 | S07 (renderer.md, "Typewriter") | unchanged for now (one cell a tick); a later release sets English pacing in characters per second, and whether our punctuation cells get the pauses | open (later release) |
| Drop shadow | every glyph item | S06 | kept (engine) plus our outline (D-008.1) | ruled (D-008.1) |
| Dialogue shade | dialogue system shade object (`0x088E4928`) | S06 | horizontal band (D-008.2, `asm/shade.asm`) | ruled (D-008.2) |
| Horizontal Japanese scene shade | one scene the owner saw (S06) | S06 | not covered by the two shade styles; check when met | open |

Shake, size changes, fades and brush styles: none found in map text control codes (S07).
