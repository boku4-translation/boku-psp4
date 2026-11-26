# Translator and reviewer checklist

Run through this for every row before moving it to `drafted` (translator) or `reviewed` (reviewer). The rules behind each item: [style-guide.md](style-guide.md).

## Before a batch
- [ ] Tag the repo (`git tag`), as the status pipeline requires.
- [ ] Load the whole Japanese script pack, all English finalized so far, the bible, the glossary and this guide (whole-game context).
- [ ] Never edit a row at `reviewed` or later without `--force`; never change a `locked.tsv` row.

## Each row
- [ ] **Meaning:** every idea in the Japanese is there; nothing is added. Unsure → `# UNSURE` with the reason.
- [ ] **Speaker:** the glossary label (or empty for narration and thoughts).
- [ ] **Voice:** sounds like this character (bible, section 2); child Boku stays simple.
- [ ] **Names and terms:** spelled as in the glossary; honorific kept only with a `# NOTE`.
- [ ] **Callbacks:** if the line is in the bible's Callbacks table, the other end matches.
- [ ] **Stock lines:** identical to their earlier uses.
- [ ] **Jokes (D-010):** every joke, pun and funny name survives; `# JOKE` on the row; no joke name "corrected" to the real term; locked joke names unchanged.
- [ ] **Effects:** every Japanese effect tag is kept in place, or `# EFFECT` explains.
- [ ] **Choices:** same row count and option order.
- [ ] **Punctuation:** no quote marks around speech, `...` for trailing off, one `!`.
- [ ] **Fit:** not shortened to fit; any condensing logged in `condense-log.tsv`.

## After a batch
- [ ] `uv run boku4 lint` has no errors; warnings read and answered.
- [ ] `uv run boku4 render` pages look right for long lines.
- [ ] Status moved for every row touched; new questions added to `QUESTIONS.md`.
