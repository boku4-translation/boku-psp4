# Contributing

Thanks for helping. Fixes to the English, bug reports from play and tool improvements are all welcome.

## The one rule: no game data in git
This repository holds only our own work: code, our translation, our font, our drawings, and patch records that contain our bytes plus "copy from the original" steps. Before you add any file, ask: **does it contain the original game's bytes, pixels or text?** If yes or unsure, it stays out.
- **No Japanese text.** The tools read the Japanese from your own disc image at run time (`boku4 import`, `extract`, `reader`). The only exception is the glyph table, `translation/glyphs.tsv` (listed in `audit-cjk-allow.txt`).
- **No game files, dumps, screenshots, savestates or audio.** They belong in the gitignored `disc/`, `work/` and `build/` folders.
- **GPL tools run as separate programs** (for example pspdecrypt). Don't copy or translate code from GPL or unlicensed projects into this one.

## Turn on the hooks once
```
git config core.hooksPath .githooks
```
The pre-commit hook runs `uv run boku4 audit --staged`, which rejects Japanese text, game data and large files. Don't bypass it with `--no-verify`: fix the file instead, or ask in an issue.

## Changing the translation
Read [docs/contributing-translation.md](docs/contributing-translation.md). In short: `uv run boku4 reader --edit` shows the Japanese next to the English, checks each line as you type, and exports an edits file you can share. The style rules are in [translation/en/style-guide.md](translation/en/style-guide.md); joke names and locked lines need a reason before they change.

## Changing the code
- Set up: copy `local.example.toml` to `local.toml`, then `uv run boku4 doctor`.
- Every recurring command is a `boku4` verb (`uv run boku4 --help`).
- Tests: `uv run pytest -q`. Translation check: `uv run boku4 lint`.
- Layout and status are in [TECHNICAL.md](TECHNICAL.md); past rulings are in [DECISIONS.md](DECISIONS.md).

## Licences
By contributing you agree that code is under [MIT](LICENSE) and the translation, font and drawings are under [CC BY-SA 4.0](LICENSE-CC-BY-SA-4.0). Third-party parts are listed in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
