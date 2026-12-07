# Adding a language

The tools are language-ready (D-001.6). Only English is translated by this project, but another Latin-script language needs no code changes. The file format is in [translation-format.md](translation-format.md).

## 1. Set up your copy
You need your own disc image (UCJS-10095 v1.02) and the tools from [TECHNICAL.md](../TECHNICAL.md), section Build.
```
uv run boku4 doctor
uv run boku4 import
uv run boku4 extract              # work/text/ja.tsv: the Japanese, on your machine only
uv run boku4 script-pack          # work/script-ja.txt and the scene table (game order, days)
```

## 2. Make the files
Pick an ISO 639-1 code, for example `de`.
```
uv run boku4 tl-init --lang de    # translation/de/: one stub row per Japanese line, status.tsv, locked.tsv
```
You can start from the English instead: copy `translation/en/` to `translation/de/`, then reset `status.tsv` to `undrafted` and empty `locked.tsv` (the English locks are English wording).

## 3. Check the font
Our font (`font/latin.txt`) covers ASCII, Latin-1, Latin Extended-A and typographic punctuation: 326 glyphs. `lint` reports every character it can't encode. To add one:
1. Draw it in `font/latin.txt` (or compose it from a base letter and a mark in `font/compose.tsv`).
2. Add the character to the charset in `src/boku4/latinfont.py`.
3. Run `uv run boku4 font --charmap` and then `uv run boku4 font --inject`. The charmap only takes cells that no Japanese text uses (research/glyphs.md, "Our Latin cells"). If it runs out, say so in an issue: the cell budget is shared with the menus.

## 4. Layout (optional)
`translation/layout.toml` has the English box under `[dialogue.en]`. A language without its own `[dialogue.<lang>]` section uses the English one. Add a section only to change something, for example `speaker_format`. Keep the box numbers equal to the `EN_*` constants in `asm/vwf.asm`.

## 5. Translate, check, look
```
uv run boku4 lint --lang de       # ids, encodability, fit, effects, locks, every surface
uv run boku4 render --lang de     # work/render/de/: each translated row's pages, drawn by the mirror
uv run boku4 reader --lang de     # work/reader/de.html: Japanese and your text side by side
uv run boku4 build --lang de      # build/boku4-de.iso
```
Read the translation charter in `CLAUDE.md` (style, fit rule, effects) before you start. Every effect in the Japanese line must stay, or carry a `# EFFECT` note.

## 6. Test in the emulator
```
uv run boku4 smoke build/boku4-de.iso --advance 3
uv run boku4 states               # once: warp savestates for every day (work/states/)
```
Load a `work/states/<iso-stem>/dayNN.ppst` in PPSSPP to jump to that day (research/harness.md, "Warp states").

## What a new language needs besides the dialogue
The day files hold the map dialogue. The rest of the game's text has its own files, and `lint` lists each surface and whether your language has files for it yet:
- **System text:** `translation/<lang>/sys-*.tsv`, one file per surface (menus, diaries, minigames, the name-entry keyboard, EBOOT strings). `tl-init` makes the stubs.
- **Voice and movie subtitles:** `voice.tsv` and `movies.tsv` (rows for each voiced clip and movie cue; format in [translation-format.md](translation-format.md)).
- **Textures:** specs in `textures/<lang>/*.toml` and your own PNGs ([texture-format.md](texture-format.md)). A language without specs keeps the Japanese pictures.
- **Fonts:** `font/latin.txt` for glyphs past what it covers (step 3), and a brush font that has your letters for the vertical strips: Knewave stops at Latin-1.

## Never commit
Nothing from `work/`, `build/` or `disc/`: they hold the game's text, pixels and memory. The pre-commit audit (`boku4 audit --staged`) checks this.
