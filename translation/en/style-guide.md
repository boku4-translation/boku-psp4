# English style guide

How we write the English. The owner's rulings are the source; this file turns them into rules a translator can apply line by line. Where a rule comes from a ruling, the ruling is named; change it only by a new ruling.

Read with: the charter in [CLAUDE.md](../../CLAUDE.md) ("Translation charter"), [DECISIONS.md](../../DECISIONS.md), the file format in [docs/translation-format.md](../../docs/translation-format.md), the [bible](bible.md) (characters, tone notes, Callbacks) and the [glossary](glossary.md). Open style calls are in [QUESTIONS.md](../../QUESTIONS.md); until the owner answers, follow the recommendation marked first there and add `# UNSURE Qn` to the row.

## Voice (D-001.3)
- **Natural, light-touch English.** Say what the line says, the way an English speaker would say it in that situation. No word-for-word structure, no added flourishes.
- **Child Boku:** short, simple words, blunt and literal, a little run-on when excited. No adult vocabulary.
- **Adult narrator Boku** (narration boxes): past tense, soft and a little melancholy, longer sentences. Keep his "I didn't know then" foreshadowing.
- **Each character keeps a voice** (bible, section 2): Grandma's sly old-lady rhythm, Kimiko's politeness, the skipper's grumbling, Mame's third-person "Mame knows". Show dialect by word choice and rhythm, not by spelling it out phonetically.
- **English word order (D-016.2):** don't keep the Japanese clause order when it reads backwards. Japanese puts the reason or condition first ("So he can save me if I drown, he practices diving"); English usually leads with the main clause ("He practices diving in the bathtub, so he can save me if I'm ever drowning"). Move a page break with the clause if needed (the page count stays). Plain pronouns for plain pronouns: *oresama* is "me", not "yours truly".
  **Model fix (B03000:009:00, owner-approved):**
  - Before: "My father is a terrible worrier. // So he can save me right away if I ever drown in the sea, // he sometimes practices diving in the bath. // Hard to believe, isn't it."
  - After: "My father worries way too much. // He sometimes practices diving in the bathtub, // so he can save me right away if I'm ever drowning in the sea. // Hard to believe, isn't it."
  - What changed: the main clause leads and the purpose follows; a stiff noun phrase ("a terrible worrier") became how a kid would say it ("worries way too much"), same meaning (*shinpaishou*, a worrier by nature); "bath" became the everyday "bathtub"; "if I ever drown" became "if I'm ever drowning" (he'd save her while it happens); the four pages stay four, each still matching a Japanese page's content.
- **Comedy timing:** keep the straight line, the twist and the deadpan reply in the same order. A punchline is short.
- **Serious scenes** (bible, tone notes) are played straight. Never add a joke.

## Names and address (D-001.3)
- **Keep Japanese names**, spelled as in the glossary. Speaker labels come from the glossary's "proposed English" column.
- **Drop most honorifics** (-san, -kun, -chan). Keep one only where it carries meaning (a joke, a relationship the scene is about), and add `# NOTE` saying why.
- **Cultural items** get a short gloss inside the line the first time they matter ("obon, the summer festival for the dead"), never a translator's note on screen. Later lines use the bare word.

## Never add, never drop (D-001.3, D-001.4)
- **Nothing that isn't in the Japanese.** `lint` warns on lines much longer than the Japanese and on numbers the Japanese doesn't have.
- **Wordplay (D-009.13, D-010):** replace a pun with an English pun that does the same job and keeps the next line logical, with `# JOKE <what the Japanese plays on, how the English keeps it>`. Never rename a joke name to the real term (Horse-face Filefish stays). If no English pun works, keep the joke's sense and flag it with `# JOKE` for review. Add each joke to the bible's "Jokes and wordplay" inventory.
- **Fit:** never shorten to fit. The engine makes room (proportional font, extra pages). Light condensing only as a last resort, logged in `translation/condense-log.tsv` for the owner (D-001.4).

## Punctuation and layout
- **Speech:** the speaker column carries the name; the text has **no quote marks** (the build writes `Name: text`, `speaker_format` in layout.toml). Quotes inside a line (someone quoting someone) use double quotes.
- **Narration** (the Japanese book-quote brackets): no speaker, no brackets.
- **Thoughts** (the Japanese round brackets): no speaker, the whole line in parentheses.
- **Ellipsis:** three dots `...` (no space before). Keep the Japanese trailing-off lines as trailing-off lines.
- **Dashes:** avoid em and en dashes (D-014): use a comma, full stop, colon or new sentence, and `...` for trailing off. Only a genuinely cut-off line may keep `—`, with a `# DASH` note. No double hyphens.
- **Exclamations:** at most one `!` (or `?!`). Japanese `!!` becomes one.
- **Numbers:** words for one to ten in dialogue, digits for times, dates ("August 13"), money, scores and anything the game counts. Yen as `50 yen`.
- **Page breaks** (` // `) only where the Japanese has a dramatic beat; otherwise let the build page the text.
- **Choices:** keep the exact row count and order (docs/translation-format.md, "Choices"). Options are short verb phrases, capitalized, no final period.
- **Menus and system text:** short, imperative, sentence case ("Save the game?"), no final period on labels.

## Effects (visual fidelity rule, CLAUDE.md)
Keep every effect tag where its meaning lands in the English (a colour on the same word, a number field where the number goes). A line that can't keep one gets `# EFFECT` with the reason. The inventory and tags: [research/text-effects.md](../../research/text-effects.md).

## Consistency
- **Repeated stock lines** (catchphrases, the shop's sign-off, the ferry announcements, the prophecy frame) are word-identical every time. Once settled they go in `locked.tsv` (owner ruling needed to change).
- **Callbacks:** when a line is a setup or payoff in the bible's Callbacks table, word both ends to match. Add new callbacks you find to the bible.
- **Glossary first:** a term in the glossary is always rendered its way. A new recurring term goes into the glossary before the second use.
