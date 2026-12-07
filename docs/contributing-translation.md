# Changing the translation

You can improve a line, fix a typo or rework the whole English without hand-editing TSV files, and then play your version through the normal patcher. The Japanese is never in this repository: the tools read it from your own disc image, on your machine only.

## 1. Set up once
You need your own disc image (UCJS-10095 v1.02), [uv](https://docs.astral.sh/uv/) and pspdecrypt (see [README-player.md](README-player.md), step 2). Copy `local.example.toml` to `local.toml` and set `[disc] iso` and `[tools] pspdecrypt`. The other tools listed there are only needed for development builds.
```
uv run boku4 doctor
uv run boku4 import               # unpack your ISO into disc/ (gitignored)
uv run boku4 extract              # the Japanese text table, work/text/ja.tsv (never commit)
uv run boku4 script-pack          # the scene table the reader groups lines by
```

## 2. Edit in the reader
```
uv run boku4 reader --edit
```
Open <http://127.0.0.1:8765/>. Every line shows the Japanese next to the English. Press **Edit** on an English cell: as you type you see the rendered text box and that line's lint (fit, pages, choices, effect tags, locked wording, dashes). **Save** writes the line into `translation/en/`. Locked lines and jokes ask before saving; read [the style guide](../translation/en/style-guide.md) and the joke rules in [CLAUDE.md](../CLAUDE.md) first. The reader only answers on your own computer.

The notation inside a line (page breaks ` // `, effect tags, choices) is in [translation-format.md](translation-format.md).

## 3. Share or keep your changes
- **Git users:** commit and diff as usual (`git diff translation/`).
- **Everyone else:** press **Export my changes** in the reader. It downloads an *edits file*: a small TSV of the lines you changed (the English before and after). Send that file to others, or keep it for the next step. Someone else merges it with `uv run boku4 apply-edits FILE`, which reports any line that changed in the meantime instead of overwriting it.

## 4. Play your version
- **With the patcher (no dev tools):** in `boku4-patcher.exe`, choose your edits file (or a translation folder) in **Custom translation**, then patch as usual. On the command line: `boku4-patch.exe patch ISO --out OUT --translation FILE`.
- **From source:** `uv run boku4 payload`, then `uv run boku4 patch ISO --out OUT --translation translation/en` (a folder replaces the shipped TSVs).

## Another language
See [adding-a-language.md](adding-a-language.md). The editor works for any language folder: `uv run boku4 reader --edit --lang de`.

## Rules for contributions
- Never commit Japanese text, game files or screenshots: the pre-commit audit checks this ([CLAUDE.md](../CLAUDE.md), legal rule).
- Translator comments (`# NOTE`, `# JOKE`, ...) describe the Japanese in English; they never quote it in romaji. `lint` warns when they do.
- Translation and docs are CC BY-SA 4.0, code is MIT.
