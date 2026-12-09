# CLAUDE.md — boku-psp4

Fan translation and patcher for *Boku no Natsuyasumi 4* (PSP, UCJS-10095 v1.02). The owner is the sole developer and does not read Japanese. Claude does the engineering and translation, and the owner rules on decisions. Rulings live in [DECISIONS.md](DECISIONS.md) as locks: never contradict a lock. Propose a new D-entry instead.

## Hard rules (never break)

### 1. Legal rule: ask before every `git add`
Ask: **"Does this file contain the original game's bytes, pixels or text?"** If yes or unsure, it stays out of git.
- Original data lives only in gitignored `disc/`, `work/` and `build/`. We commit only our own work: code, our translation, our font, our drawings, and patch records that hold only our bytes plus "copy from original" ops.
- **No Japanese text is committed.** Japanese is joined in at runtime from the user's local import (reader, lint, render). The one exception is the glyph table: the owner granted it (D-006) and it is listed in `audit-cjk-allow.txt`.
- GPL and unlicensed repos and tools may be **read** for understanding, but never copied, translated line by line or vendored. GPL tools (for example pspdecrypt, GPLv3) run only as **separate programs** through subprocess. Check each tool's license before depending on it, and record it in TECHNICAL.md.
- The pre-commit hook runs `uv run boku4 audit --staged`. Never bypass it with `--no-verify`. If it rejects something, fix the file or ask the owner.

### 2. Publishing rules (D-047)
The repo is published at `github.com/boku4-translation/boku-psp4`.
- **Every push, release, visibility or settings change needs the owner's yes in chat**, given for that action.
- **No contact with anyone outside the project** (issues, pull requests, comments, forums, emails) without the owner's OK for each message. Claude drafts; the owner decides and usually sends.
- Commits use the neutral identity `boku4-tl` (`boku4-tl@users.noreply.github.com`), never the owner's name.
- Nothing from `disc/`, `work/`, `build/` or `release/` goes to GitHub, except the release zips attached to a GitHub release.

### 3. Owner decisions
If something is the owner's call (scope, style, legal grey areas, anything public), stop and ask. Record the answer in DECISIONS.md.

## How we work

### Sessions and sprints
- Sprint briefs and handoffs live outside the repo, in `../_private/sprints/`. The session protocol (start and end steps, mid-sprint handoffs) is imported through the gitignored `CLAUDE.local.md`.
- One sprint is one session. Tag `pre-sNN` at the start and `sNN-done` at the end (or `sNN-partN` for a mid-sprint break).
- **Model tiers:** Opus orchestrates every session and does reverse engineering, asm, translation (Opus-TL) and the independent review pass (Opus-REV). Sonnet sub-agents do mechanical work: extraction, tooling, tests, lint and batch runs. Give sub-agents precise briefs, and check their output before committing.

### Commands
- One entry point: `uv run boku4 <verb>`. **Every recurring command becomes a `boku4` verb**, so no one-off scripts are left lying around. Verbs not built yet exit with "not implemented (Sxx)".
- Run `uv run boku4 doctor` at session start. Tool paths live in gitignored `local.toml` (template: `local.example.toml`).
- Tests: `uv run pytest -q`. Read `.claude/rules/tests.md` before touching `tests/`.

### Docs
- **Every fact lives in exactly one file.** Link to it instead of copying it.
  - TECHNICAL.md: layout, status, build.
  - DECISIONS.md: rulings.
  - PLAN.md: task IDs and status.
  - `research/*.md`: reverse-engineering findings.
  - `docs/`: contributor guides.
- **TECHNICAL.md Status is updated in the same commit as the change it describes.**
- **Addresses:** write file locations as `file+offset` (for example `cdimg0.img+0x1A2B00`, `M_0101.bin[1]+0x3C`) and RAM locations as `address+symbol` (for example `0x08812340 (msg_draw)`). Say whether an EBOOT address is a file offset or a virtual address.

## Translation charter (from D-001)

### Style
Natural, light-touch English:
- Keep the Japanese names.
- Drop most honorifics. Keep one only when it carries meaning, and leave a `# NOTE` comment saying why.
- Give cultural items a short gloss in the line itself. No translator's notes on screen.
- Keep Boku's childlike voice: simple words, wonder, a little run-on.
- Never add content that isn't in the Japanese. `lint` checks for this.

### Fit rule
Engineer first: proportional font (VWF), extra pages, bigger boxes. Light condensing is the last resort, and every condensed line gets an entry in `translation/condense-log.tsv` for the owner to review.

### Visual fidelity
English must be readable and true to the original's look: fonts, colours, shadows, outlines and above all **text effects** (shake, size, colour, typewriter speed and pauses, fades, handwritten styles). Every effect the original uses gets an English equivalent, or a DECISIONS ruling that drops it. Never drop one silently. The inventory is [research/text-effects.md](research/text-effects.md); add every effect you find there. In the TSVs effects are inline tags, and a line that can't keep one carries a `# EFFECT` note.

### Jokes and wordplay (D-010)
Jokes, puns, funny names and running gags must survive translation. **Before renaming or "correcting" any name or term, check whether it is a joke**: never replace a joke name with the real-world or literal term if that kills the joke (the fish Horse-face Filefish is not just "Filefish"). When unsure, keep the joke and add a `# JOKE` note for review. Lines whose humour depends on wording carry `# JOKE` (what the joke is, how the English keeps it). Joke names are tagged `joke` in the glossary and locked in `locked.tsv`. The inventory is the bible's "Jokes and wordplay" section; every Opus-REV pass flags lost or flattened jokes.

### Uncertainty
Use `# UNSURE` with a reason. Questions for the owner go to `QUESTIONS.md`. Never guess silently.

### Status pipeline
Each line moves through `undrafted → drafted → reviewed → checked → rendered → finalized`.
- Tag before any batch run.
- Batch tools skip IDs at `reviewed` or later unless `--force` is given.
- `locked.tsv` wording is never changed without an owner ruling.

### Languages
The tools are language-ready: `translation/<lang>/` folders, a `--lang` flag, and accented Latin glyphs. Only English is translated.

## Repo map
`src/boku4/` CLI and library · `asm/` armips patches · `translation/en/` TSVs · `textures/en/` texture specs and our PNGs · `font/` our Latin font · `research/` RE notes · `tools/` dev helpers (PPSSPP harness) · `tests/` · `docs/`.
Gitignored: `disc/`, `work/`, `build/`, `release/`, `local.toml`, `CLAUDE.local.md`.
