# Translation format

How the files in `translation/<lang>/` work. Code: `src/boku4/translation.py`. The Japanese is never stored here: tools join it in at run time from your own import (`work/text/ja.tsv`).

## Files
| File | Content |
|---|---|
| `dayNN.tsv`, `any.tsv` | the lines, one file per day (`any` = not placed yet). The split follows `work/text/scenes.tsv` and may change when the day variable is decoded; ids never change, so moving rows between files is safe |
| `voice.tsv` | subtitles for voice clips that no text carries (D-038: the sumo games, the ending's untexted lines). Id `VOX:<clip>` |
| `movies.tsv` | subtitles for the movies' speech and song lyrics (D-037). Id `MOV:<movie>:<nn>`; the cue's timing and kind (`speech`, `lyric`, `sign`: a caption for burned-in sign text, D-040.1, drawn white at the top, or `credit`: a burned-in staff credit, D-041, one smaller white line at the very bottom, stacked when several roles are up at once, with any speech cue lifted above it; an optional `side`, `left` or `right`, moves a credit line off the card's burned-in names, D-046.4) are in `translation/movie-cues.tsv`, shared by every language |
| `status.tsv` | `id<TAB>status` for every row |
| `locked.tsv` | `id<TAB>digest<TAB>ruling`: wording the owner locked. The digest is the first 12 hex digits of SHA-1 over `speaker<TAB>text`; `lint` fails if a locked row changes. Change one only with a new owner ruling |

`boku4 tl-init --lang <lang>` adds a stub row for every Japanese line no file covers yet. It never changes existing rows.

**Subtitle rows** (`voice.tsv`, `movies.tsv`): the Japanese is what speech recognition heard, not game text, so it can be wrong (sung lyrics most of all): listen to the clip in `work/voice/wav/` when a line reads oddly, and add `# UNSURE` when unsure. To get it locally: `boku4 voice`, `boku4 whisper --kind voice-only,bank-only`, `boku4 whisper --kind movie --timed`, then `boku4 voice --subtitles` (writes `work/voice/ja.tsv`). A subtitle is one cue on screen: at most two rows of the dialogue box width, 448 px (a credit: one row of 550 px, drawn at 80 %, so 440 px on screen; at most 4 credit lines at once, D-041.4) and no ` // ` pages (`lint`); the speaker column is for translators and is not drawn.

## Rows
```
id	speaker	text
H06000:000:00	Mom	Here we are! It's a long way from the city, isn't it?
# NOTE "Mom" for okaa-san throughout.
```
- **id** is `map:event:pair` (research/event-bytecode.md). Identical Japanese lines share one row: the row's id picks the group, and its English goes to every text in the group (22,373 texts, 3,869 groups). To give one occurrence different English, add another row with that occurrence's id: it overrides only that id.
- **speaker** is the English name, or empty (narration, Boku's thoughts, signs). The build writes `speaker_format` from `translation/layout.toml` (`{speaker}: {text}` for now; a later release may change it), so the text column never repeats the name.
- **text** is the English line. Tabs and line ends are not allowed inside it.

## Inside the text
| Write | Means |
|---|---|
| plain text | wrapped and paged automatically to the English box (`vwf.wrap`, research/renderer.md) |
| ` // ` (space, two slashes, space) | force a new page |
| `{n}` | force a new row (lists, letters) |
| `{color}`...`{/color}` | the second text colour: pencil grey in horizontal text (`asm/pencil.asm`); used for the words written in a diary drawing (D-030) |
| `{num:5E}` | a number the game fills in (here from variable 0x5E, up to 3 digits); keep the same tag where the number goes |
| `{G:hex}` | a raw glyph cell (rare: a symbol we keep from the Japanese font) |
| `{X:hex}` | any other control word, kept as is |
| `{empty}` | (the whole text) nothing is drawn. Some menus build one phrase from several texts, each drawn at an x position fixed for the Japanese; write the English phrase in the first text and `{empty}` in the others, so wider English pieces don't run into each other. A blank text column would mean "not translated yet" |

The effect tags and what each one does: [research/text-effects.md](../research/text-effects.md). Every effect in the Japanese line must appear in the English line, or the row needs a `# EFFECT` note saying why (lint checks this).

Page timing is automatic. In voiced (auto-advancing) lines every English page stays up at least 1 s plus about 20 characters a second, even past the end of the voice clip, and a button press still turns the page (`asm/pagetime.asm`).

## Empty slots
A few diary drawings have no caption at all: their DIAC child is empty (size 0), so `extract` lists no Japanese for them. A row may still give such an id English (`systext.blank_slots`, only for the surfaces in `systext.FILLABLE`); it needs a status and a `# NOTE` or `# EFFECT` saying why, and the build appends the string to the archive without moving any other child.

## Choices
A choice list is one text shown by the choice command (research/event-bytecode.md, "Choices"): its `{n}`-separated rows are the prompt rows, if any, then one row per option. The game takes the number of options and the box from a fixed preset, so **keep the exact row count and the option order**. `lint` checks the row count.

## System text sizes
Menus, lists and captions (`sys-*.tsv`) are never paged. An optional `[system.<CODE>]` section in `translation/layout.toml` can set `max_px` (the widest row in pixels, with our Latin widths). Then a one-string-per-child (S) row is word-wrapped to it, and an explicit `{n}` still forces a break; a fixed list item (L) is never wrapped, and `lint` reports an L item wider than `max_px`. `max_lines` (optional) makes `lint` report an S row that needs more rows. `fixed_advance` (optional) is the advance of non-Latin cells, and defaults to the dialogue box's. With no `max_px` set, nothing is wrapped. Choice lists stay as written. `build`, `lint`, `render` and `reader` measure the same way (`translation.system_fit`).

## Comments
A line starting with `#` belongs to the row above it:
- `# NOTE` a translator's note (why a word was chosen, a kept honorific)
- `# UNSURE` doubt about the meaning, with the reason; questions for the owner also go to `QUESTIONS.md`
- `# VOICE` something about the voice clip (it says more or less than the text)
- `# EFFECT` why the line does not keep one of the Japanese effects
- `# JOKE` the line's humour depends on wording: what the joke is in the Japanese and how the English keeps it (D-010)
- `# DASH` why this row keeps an em or en dash: speech cut off where an ellipsis would read wrongly (D-014); without it lint warns

Comments describe the Japanese in English and never quote it, in romaji either (D-042.2): "the pun on the fish's name", not the line itself. One romaji word the note explains may stay; names are capitalised. Lint warns on two or more lowercase romaji words in a row (`lint.romaji_problems`).

## Status
`undrafted` → `drafted` → `reviewed` → `checked` → `rendered` → `finalized`. Batch tools skip rows at `reviewed` or later unless given `--force`. Tag before any batch run.
`uv run boku4 status [--lang L]` prints the status counts per file; `status --set STATUS TARGET...` sets a status on TSV paths or row ids (`--force` also changes rows at `reviewed` or later).

## Building
```
uv run boku4 build --lang en              # build/boku4-en.iso: EBOOT patches, our font, translated lines
uv run boku4 build --lang en --fill id    # untranslated lines show their id (a stub build for testing)
```

## Editing in the reader, and edits files
`uv run boku4 reader --edit` serves the reader on http://127.0.0.1:8765/ with an Edit button on every English cell: a text box, the rendered pages as you type and that row's lint. Save writes the row's text back into its TSV (nothing else in the file changes) and resets its status to `drafted`. A locked row, a `# JOKE` row or a row in `joke-names.tsv` asks before saving. Comments and speakers are edited in the TSV itself.

"Export my changes" downloads an **edits file**: UTF-8 TSV with the header `id<TAB>old<TAB>new`, one row per changed text (the English before, the English after; no tabs or line breaks). `uv run boku4 apply-edits FILE` merges one into `translation/<lang>/`, and the patcher takes one with `--translation FILE`. An edit whose row is gone, or whose row has changed since (its text is no longer `old`), is a conflict: it is reported and not applied.
