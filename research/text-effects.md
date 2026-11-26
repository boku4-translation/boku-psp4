# Text effects (inventory)

Every control code or render path that changes how text looks or moves. The rule (CLAUDE.md, "Visual fidelity"): each effect gets an English equivalent, or a DECISIONS ruling that drops it. Status values: `found`, `mapped` (the English build reproduces it), `ruled` (a DECISIONS entry), `open`.

Reference captures of the Japanese effects go in `work/style-ref/` (game pixels: never committed).

## Translation tags
The inline tags a translator writes in `translation/<lang>/*.tsv` (format: [docs/translation-format.md](../docs/translation-format.md)). `textcodec` turns them into control words, and `lint` checks that the English keeps every effect the Japanese line has, or carries a `# EFFECT` note.

| Tag | Words | Meaning |
|---|---|---|
| `{color}`...`{/color}` | 0x8008 ... 0x8009 | the text system's second colour (+0x24) |
| `{num:8007}`, `{num:800A}` | 0x8007, 0x800A | a runtime number field (kept as is; see below) |
| `{G:hex}` | a cell | a raw glyph cell (a Japanese glyph kept on purpose) |
| `{X:hex}` | any control word | any other control word, kept as is |

## Inventory
| Effect | Where | Found | How English reproduces it | Status |
|---|---|---|---|---|
| Second colour (0x8008/0x8009) | layout routines `0x088E30D4`/`0x088E33A8` switch the item colour to the text system's +0x24 | S06 (renderer.md) | `{color}` tags; the horizontal routine handles them unchanged. **No map text uses them** (S07 count: 0 of 22,373); menus and other surfaces not checked yet (S08) | mapped |
| Number fields (0x8007, 0x800A) | 168 uses in two C05000 events, all unvoiced ("tickets left: N"); the digits come in at run time | S07 | kept as `{num:...}` in the English at the matching place; what fills them is S08's job (system text) | open |
| Page timing (0x8002 N) | every voiced multi-page string | S07 (renderer.md, "Page timing") | `asm/pagetime.asm`: a reading minimum per page; a press still skips | mapped |
| Typewriter reveal | manual (button) messages; per-state rates at `0x08AC1B84`; extra pauses after cell 0x012, newlines and cells 0x001-0x002 | S07 (renderer.md, "Typewriter") | unchanged for now (one cell a tick); V1 sets English pacing in characters per second, and whether our punctuation cells get the pauses | open (V1) |
| Drop shadow | every glyph item | S06 | kept (engine) plus our outline (D-008.1) | ruled (D-008.1) |
| Dialogue shade | dialogue system shade object (`0x088E4928`) | S06 | horizontal band (D-008.2, `asm/shade.asm`) | ruled (D-008.2) |
| Horizontal Japanese scene shade | one scene the owner saw (S06) | S06 | not covered by the two shade styles; check when met | open |

Shake, size changes, fades and brush styles: none found in map text control codes (S07). Textures (S12/S13) and movies (S14) add their own rows here.
