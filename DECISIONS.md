# Decisions

Owner rulings, recorded as **locks**. A lock is changed only by a new entry from the owner that supersedes it. Claude proposes and the owner rules.

## D-001: Project charter (locked, 2026-11-22)

| # | Topic | Ruling |
|---|---|---|
| D-001.1 | Scope | Full PS1-level scope, staged: (1) text and menus, (2) textures, (3) voice and movie subtitles. |
| D-001.2 | Version control | ~~Local git only, with no remote. Nothing public until the owner's written sign-off (S17). No outside contact until release.~~ **Superseded by D-047.1** (signed off in D-045). |
| D-001.3 | Style | Natural, light-touch English. Keep names, drop most honorifics, use short in-line glosses for cultural items, keep Boku's childlike voice. |
| D-001.4 | Fit rule | Engineer first (proportional font, extra pages, bigger boxes). Light condensing only, with a logged entry for owner review. |
| D-001.5 | Title screen | Keep the Japanese logo and add a small English subtitle line. |
| D-001.6 | Languages | Language-ready (`translation/<lang>/`, `--lang`, accented Latin glyphs). Only English is translated. |
| D-001.7 | Licenses | MIT for code and asm. CC BY-SA 4.0 for translation, our textures and docs. GPL tools only run as separate programs and are never copied in. |
| D-001.8 | Patcher | A custom app for Windows, macOS and Linux. It verifies the ISO, decrypts locally, applies our data, and outputs ISO or CSO (built in), or CHD only if `chdman` is found. xdelta later, only if it can avoid shipping Sony's code. |
| D-001.9 | Testing | Minimal hands-on play: automate through PPSSPP. The owner spot-checks at milestones. |
| D-001.10 | Models | Opus orchestrates every session. Opus sub-agents do reverse engineering, asm, translation and an independent review pass. Sonnet sub-agents do mechanical work. |
| D-001.11 | Hardware | NVIDIA GPU available (Whisper large-v3 runs locally). PPSSPP is installed in S00. |

## D-002: Commit identity (locked, 2026-11-22)
Commits use the pseudonym `boku4-tl <boku4-tl@users.noreply.github.com>`, set in the repo's local git config only. The owner's personal identity is never committed.

## D-003: WSL2 deferred (open, 2026-11-22)
The owner deferred the WSL2 install (it needs admin rights). `doctor` reports WSL2 and mutmut as PENDING. The mutmut smoke test moves to T1 at the latest. If WSL2 is never installed, the fallback is cosmic-ray on native Windows, and S16's Linux build needs another route. That would need a new ruling.

## D-004: Emulator pin (locked, 2026-11-22)
PPSSPP **v1.20.4** (Windows x64, portable), the latest official release on 2026-11-22. It meets D-001.11's "1.19+". `doctor` pins it and warns on any other version.

## D-005: EBOOT distribution (recorded, 2026-11-25; within D-001.8)
The patcher decrypts the user's own `EBOOT.BIN` locally with pspdecrypt, run as a separate program. It converts the result to a static ELF at 0x08804000 with free space after the bss, applies our patch record, and writes the result as a plain-ELF `EBOOT.BIN`. The record holds only our bytes plus copy-from-original ops. The loader-stub alternative (no decryption) was judged and rejected in S02. Details and risks: [research/eboot.md](research/eboot.md). This sits inside D-001.8 ("decrypt locally"); the owner may override it.

## D-006: Glyph table is committed (locked, 2026-11-25)
`translation/glyphs.tsv` maps each font cell to its character and is committed. It is the single CJK exception in `audit-cjk-allow.txt`: single characters only, no game sentences. Reason: it was made by vision labeling plus a proofread of the decoded text, so it cannot be regenerated on a user's machine. How it was made: [research/glyphs.md](research/glyphs.md).

## D-007: GO after M1, and scope rulings from S05 (locked, 2026-11-25)
The owner read the S05 GO/NO-GO memo (text inventory: [research/surfaces.md](research/surfaces.md)).

| # | Topic | Ruling |
|---|---|---|
| D-007.1 | GO/NO-GO | **GO**, full scope as in D-001.1. |
| D-007.2 | Translation sessions | S09–S11 are **merged** where possible. S09 drafts the whole game in one session with the full Japanese loaded, in game order, committing per day. If S09 runs out of room it continues in parts (S09 part 2, ...), and each part still loads the full Japanese (only earlier English may be condensed). S10 is the independent review pass. S11 resolves the review flags, does the whole-game consistency review and the owner spot-check, and tags `m2-text`. |
| D-007.3 | Name entry | **Latin keyboard.** The name-entry screen gets English letters: new keyboard rows, its layout tables, the keyboard texture and the EBOOT table that turns the name into the save title. Planned in S08 (text and tables) and S12 (texture). |
| D-007.4 | Movie credits | **Leave the burned-in Japanese** in mv01/mv03 (credits, title card, signs). English goes on top through the S14 overlay. No re-encoded footage is shipped. |

## D-008: English dialogue look (locked, 2026-11-25)
The owner compared mock-ups in S06 (shadows, outline, band, bold, a grey-level redraw) against the original Japanese, then the chosen styles in PPSSPP. Engineering record: [research/renderer.md](research/renderer.md).

| # | Topic | Ruling |
|---|---|---|
| D-008.1 | Dialogue glyphs | **Bold with a black outline, softened ("Row 3"):** the bold side at 65%, outline full on edges and half at corners, no second ring. The engine's own drop shadow stays. A grey-level redraw of the font was tried and not chosen. |
| D-008.2 | Dialogue shade | The game's vertical shade becomes a **horizontal band** behind the English rows, in the game's own colour and opacity, shown exactly when the game shows its shade (no shade where the original has none). |

## D-009: Translation style, QUESTIONS.md batch 1 (locked, 2026-11-26)
The owner's answers to [QUESTIONS.md](QUESTIONS.md) batch 1 (S08), with Q3, Q5, Q7 and Q12 settled after a short workshop.

| # | Topic | Ruling |
|---|---|---|
| D-009.1 | House adults' labels (Q1) | Role labels: "Uncle", "Aunt", "Grandma", "Mr. Yoshida". |
| D-009.2 | Boku's family (Q2) | "Father", "Mother", "Sis", "Uncle No. 2" (the stiff Father/Mother keeps the aunt's joke). |
| D-009.3 | Noa's label (Q3) | "Manga Big Sis". The Japanese calls her by her family nickname (she is Taiyo's big sister); the word order follows the Japanese. |
| D-009.4 | Addressing Boku (Q4) | Drop -kun and -chan; "kiddo" or similar only where the teasing matters. |
| D-009.5 | Meaningful honorifics (Q5) | Keep "Kayo-chan" (with a one-time in-line gloss); "Princess Tomoko" in speech, label "Tomoko"; "old Heisuke"; drop -chan from Mame; "Ham-chan" only where its joke needs it. |
| D-009.6 | Nickname labels (Q6) | "Seventy-Five" (the skipper) and "Postal Beard" (the postmaster). |
| D-009.7 | Noa's "otaku" (Q7) | "pardner": an odd, catchy way to say "you" that she tries to spread, the same word in every line. |
| D-009.8 | Catchphrases (Q8) | The proposed wordings are approved and go in `locked.tsv` when their rows are drafted. |
| D-009.9 | Grandma's story (Q9) | No title on screen; "The Tale of Heisuke" in our notes. |
| D-009.10 | Island names (Q10) | Keep Kocchi, Acchi, Tonari...; the meaning is explained in the line that jokes about it. |
| D-009.11 | Long vowels (Q11) | Plain English spelling, the usual practice: Taiyo, Ryugu, Nanajugo. |
| D-009.12 | Collectible erasers (Q12) | "Rubber-Monster" / "Rubber-Monsters" (the owner's word: monster + *gomu*, rubber, as in *keshigomu*, eraser); "Rubber-Monster sumo", "rare Rubber-Monsters". If a menu can't fit it, the menu is widened (D-001.4). |
| D-009.13 | Puns (Q13) | Replace with an English pun that does the same job and keeps the next line logical. A substitute pun is **not** "added content" under D-001.3. Each one is logged for owner review. |
| D-009.14 | Dialect (Q14) | Word choice only; no spelled-out accents. |
| D-009.15 | Food and culture (Q15) | English fish and food names where a common one exists; festival words in Japanese with a short gloss the first time. |

## D-010: Jokes and wordplay (locked, 2026-11-26)
The owner's ruling (S08): jokes, puns, funny names, wordplay and running gags must survive translation. A name or term that carries a joke is never replaced with a literal or real-world term if that kills the joke (example: the fish called Horse-face must not become "Filefish", even though that is the species). Rule in [CLAUDE.md](CLAUDE.md) ("Jokes and wordplay"); `# JOKE` notes in the TSVs; joke names tagged `joke` in the glossary and locked in `locked.tsv`; the inventory is the bible's "Jokes and wordplay" section; every review flags lost jokes, and a dedicated humour review (J1) follows S11. First lock: Horse-face Filefish (5 rows). The owner briefly shortened it to "Horse-Face" and then chose the full name back the same day, since it keeps both the horse-face jokes and the filefish pun.

## D-011: QUESTIONS.md batch 2 (locked, 2026-11-26)
The owner took the recommendations on [QUESTIONS.md](QUESTIONS.md) batch 2 (S08 system-text review).

| # | Topic | Ruling |
|---|---|---|
| D-011.1 | Half-Japanese Rubber-Monster names (Q16) | Translate the four: Man of the Food Stall, Big Haul Fisher, Adventure Antarctica, The Sunflower. The other names keep how they sound (The Kaisoku, Mokumoku-jii, Autobai Joe, Super Wanwan Nine...). |
| D-011.2 | 1980s Japanese pop references in the password quiz (Q17) | Keep them as names (the game's 1985 setting); translate only the plain-word parts. No hints added on screen. |

## D-012: QUESTIONS.md batch 3 (locked, 2026-11-26)
The owner's answers to [QUESTIONS.md](QUESTIONS.md) batch 3 (S08 part 4).

| # | Topic | Ruling |
|---|---|---|
| D-012.1 | Title screen subtitle line (Q18) | "My Summer Vacation 4: The Seto Inland Sea Boy Detectives - 'Me and the Secret Map'" (the owner's wording; drawn under the Japanese logo in S12, D-001.5). |
| D-012.2 | Name length (Q19) | Keep the game's limit of 4 letters. No change to the name buffer or the save callers. |

## D-013: Dark menu text look (locked, 2026-11-26)
The owner saw the bold, outlined dialogue glyphs in black on the light menu panels (S08 part 7) and found them unreadable. Engineering record: [research/renderer.md](research/renderer.md) "Plain twins for dark text".

| # | Topic | Ruling |
|---|---|---|
| D-013.1 | Dark text on light panels | **No bold, no outline or inner shading, light anti-aliasing.** Text drawn in a dark colour uses plain Latin glyphs with pixel-art smoothing; light text keeps the D-008.1 dialogue style. Seen and approved on the Monster Eraser bios. |

## D-014: Em-dashes (locked, 2026-11-26)
The owner's ruling: em-dashes have become a cliche of LLM-written prose, so the in-game English and the player-facing README avoid them where another mark works.

| # | Topic | Ruling |
|---|---|---|
| D-014.1 | Replacements | Default: a comma, a full stop, a colon or a new sentence. Japanese long dashes, ellipses and long-vowel marks used for trailing off or hesitation become `...`. |
| D-014.2 | Exception | Speech genuinely cut off or interrupted ("Wait, I didn't m—"), only where an ellipsis would read wrongly. Each such row carries a `# DASH` note. |
| D-014.3 | Enforcement | `lint` warns on every — or – in English text without a `# DASH` note; `lint --stats` reports the total. The em-dash glyph stays in the font. |

## D-015: QUESTIONS.md batch 4 (locked, 2026-11-27)
The owner's answers to [QUESTIONS.md](QUESTIONS.md) batch 4 (S09 draft): Q23-Q25 answered directly, Q20-Q22 by taking the recommendations.

| # | Topic | Ruling |
|---|---|---|
| D-015.1 | Sayuri's nickname "Bijin-chan" (Q23) | "Pretty Lady", as drafted. |
| D-015.2 | The cheer "ei ei oo" (Q24) | "Let's go!" where it makes sense: the send-off before setting out (E01201:000:27). The two cheers that close a bug sumo contest (C08001:016:27, C08003:016:27) celebrate something finished, so they stay "Hip, hip, hooray!". |
| D-015.3 | The ferry's departure call (Q25) | The recommendation (A): "Right then! Kazenoura Shipping's No. 75 Ogo Maru, departing ...!" as drafted, locked in S11 with the other catchphrases (D-009.8). |
| D-015.4 | Taiyo's and Noa's "chichiue / hahaue" (Q20) | "Honored Father" / "Honored Mother"; Grandma's joke "Honored Granny" ("Most Honored Granny" / "Most Honored Mother" for the -sama forms). |
| D-015.5 | Full-name order (Q21) | Given name first: "Mei Kawanuma", "Tomoko Shiroya", "Sayuri Hashimoto", the mailbox "Yukio / Mako Shimanami". |
| D-015.6 | Boku's "poop" slip (Q22) | "Yeah, hell... hello. Ah! I said 'hell'!" (option A). |

## D-016: S11 spot-check (locked, 2026-11-28)
The owner played days 1, 4, 6, 9, 14, 20, 25 and 30 of the English build from the warp states (`boku4 play`) and took the recommendations on the three questions.

| # | Topic | Ruling |
|---|---|---|
| D-016.1 | M2 text | Approved: "generally pretty good". The owner's line fixes are applied (C05000:001:02, B05200:056:00, B03000:009:00; A03012:005:03 with the first, same *oresama*). |
| D-016.2 | Word order | Some lines read "backwards": they keep the Japanese clause order (reason or condition first, then the main clause). English puts the main clause first where that reads more naturally. The owner's model fix is B03000:009:00 (worked through in the style guide, "English word order"). Also avoid stiff stock phrases for plain pronouns ("yours truly" for *oresama*). |
| D-016.3 | "kiddo" | Kept only where someone teases Boku (the 9 rows with a `# NOTE`); elsewhere Boku-chan is "Boku" (as D-009.4). |
| D-016.4 | Ending check | The PPSSPP check of a category ending and the fallback moves to S17 (research/endings.md "Reaching an ending in PPSSPP"). |
| D-016.5 | Untranslated text found | Day 1: the bug-net button hint (a field-prompt texture, S12) and the Yoshida shop's menus (the "what will you do?" choice, still vertical, and the buy screen: items, prices, header, buttons), which the S05 inventory missed. The shop is a new text surface. |
| D-016.6 | `m2-text` | Held until the shop surface (D-016.5) and the word-order pass (D-016.2) are done (S11 part 3). |

Correction (2026-11-29, D-017.5): the bug-net button hint in D-016.5 is glyph text (the HINT list in map child 10), not a texture. It was translated in S11 ("Press R to ready the bug net").

## D-017: J1 joke review and QUESTIONS.md batch 5 (locked, 2026-11-29)
The owner read the J1 humour review (`boku4 joke-review`; review files `docs/archive/reviews/j1-r1..r3.tsv`, moved there by D-044.5: 386 items, 15 flattened, none lost) and took every recommendation.

| # | Topic | Ruling |
|---|---|---|
| D-017.1 | Flattened jokes | Option 1 of each review card is applied: B24000:000:06 "Elementary, my dear biscuit", C08000:019:10 (stories / upstairs), B05200:038:01 (ogre... I mean, big brother), A10000:006:01 (doormat), AQ:032:006, AQ:035:006, AQ:036:006 (Pettan), DIAC:653, 657, 658, 663, 901, DIAS:020, MONK:000. Each is a D-009.13 substitute pun or in-line gloss. |
| D-017.2 | Joke-name locks | All 30 proposed terms are locked by name in `translation/en/joke-names.tsv` (lint fails if a term leaves one of its rows); the rows keep their other wording free. |
| D-017.3 | Q26, Q27 (locked rows) | A03200:016:04 "With that in mind, he slipped quietly out..."; C05000:005:02 and B05200:000:02 "What a truly infuriating brat!" (keeps the stock line's shape for B21200:002:02). The three rows are relocked with the new wording. |
| D-017.4 | Q28 | Grandma's "Is that so" stays as her voice. |
| D-017.5 | Q29 | The D-016.5 correction above. |

## D-018: Texture translation: fansub-style overlays (locked, 2026-11-30)
The owner's ruling before S12. It covers S12 and S13, "for now": the format must let a later version replace an asset fully.

| # | Topic | Ruling |
|---|---|---|
| D-018.1 | No paint-outs | Japanese text in textures is **not painted out**. The English is added on top of it or next to it, the way good anime fansubs typeset signs, with outlines, glow or plates where needed and fonts that match the original. |
| D-018.2 | Placement | In this order: empty space next to, under or between the Japanese; space made by enlarging the sprite's rectangle; on top of the Japanese. A plate may cover Japanese text on small labels with no room, as background shading; the pixels underneath are never reconstructed. |
| D-018.3 | Modes | `overlay` is the default. `replace` only for textures that work as glyph or key sheets: the diary-cover name texture (D-007.3) and the name-entry keyboard texture if it is still needed. Any other `replace` needs a new ruling. `skip` needs a reason. |
| D-018.4 | What is committed | Strings, positions, styles, openly licensed fonts with their licences, and our own transparent PNG layers. Composites, crops and PSDs hold original pixels and stay in `work/`. |
| D-018.5 | Safety | Pixels outside an overlay must decode exactly as before (checked by the build). Output is deterministic. |
| D-018.6 | Pilot first | S12 makes a pilot of about six varied textures, and the owner reviews it before any batch work. |
| D-018.7 | Manual rework | The owner may rework a tricky texture by hand from a layered PSD (kept in `work/`): the English layer only, exported as a transparent PNG of the same size. |

## D-019: Overlay fonts in the repo, audit exemption by hash (locked, 2026-11-30)
The owner approved downloading Nunito, Dosis, Knewave and Patrick Hand (SIL OFL 1.1, google/fonts) and committing them with their licences. The audit's disc-match check flagged them: every match is a 32-byte stretch of zeros with at most 2 non-zero bytes, and the disc import holds no TrueType font. Ruling: the check skips **only these four exact files**, listed by path and SHA-256 in `audit-disc-allow.txt`. Any changed byte is checked again, and all other files are checked as before. A new entry needs a new ruling.

## D-020: Texture pilot review (locked, 2026-11-30)
The owner reviewed the S12 pilot gallery and approved it for batch work.

| # | Topic | Ruling |
|---|---|---|
| D-020.1 | Dense hint memos | The translucent paper-white plate over the Japanese body, with the English on it (as memo-120). |
| D-020.2 | Vertical brush strips | Upright English letters in capitals, stacked one under the other, instead of text turned sideways (approved as "BOKU WINS!"). |
| D-020.3 | Desk bubbles with two Japanese lines | A bigger bubble, drawn by us in the same style, with the English under the Japanese (needs position work in code). |
| D-020.4 | Other pilot styles | Approved as shown: title subtitle, field prompts with an English row, button guides with the English to the right, one-line desk bubbles. |

## D-021: S12 part 2 texture review (locked, 2026-11-30)
The owner reviewed the part 2 gallery. Supersedes D-020.4 for button guides and field prompts, the quote marks in D-012.1, and adds the `replace` uses D-018.3 asks a ruling for.

| # | Topic | Ruling |
|---|---|---|
| D-021.1 | QUESTIONS.md batch 6 (Q30-Q33) | The recommendations: fishing log plates stay; the radio exercise card and toothbrush calendar stay skipped; "Hardcore Passwords"; the title's subtitle up and the rows down. |
| D-021.2 | Controller button labels | **English only:** the Japanese words go, the game's button icon stays (`replace`). The field prompts too (confirmed by the owner, 2026-11-30). |
| D-021.3 | Eraser record | "WIN" and "LOSS" replace the Japanese. |
| D-021.4 | Memo 076 | The translucent plate, like the other memos (D-020.1). |
| D-021.5 | Title subtitle | "Me and the Secret Map" in double quotes; clear of the menu rows. |
| D-021.6 | Sizes | Larger English on the fishing rigs, the settings panels, the 50-yen notes and the signs (sign text may stick out of the silhouette a little). |
| D-021.7 | Rubber-Monster poster | Slightly transparent white containers over the Japanese labels, with the English on them; nothing is drawn over the characters. |

## D-022: Speech bubbles in English only (locked, 2026-12-01)
The owner's ruling after S12 part 3. Supersedes D-020.3 (the English under the Japanese) and D-020.4 for desk bubbles, and adds the `replace` use D-018.3 asks a ruling for. The bigger bubbles of D-020.3 stay.

| # | Topic | Ruling |
|---|---|---|
| D-022.1 | Speech bubbles | The Japanese text goes completely; only the English stays. This covers every speech bubble done in S12: desk, insect set, diary, both sumo games (with the "In Use" / "Used" badges and the "New Move!" burst), Jumbo and the tournament. |

## D-023: S12 part 3 review, QUESTIONS.md batch 7 (locked, 2026-12-01)
The owner took the recommendations on all of batch 7 and asked for one change.

| # | Topic | Ruling |
|---|---|---|
| D-023.1 | Long names on the brush strips (Q34) | Keep the full names; the letters get smaller. |
| D-023.2 | Boards and chalk in the bug-sumo base (Q35) | Keep the English over the lower part of the Japanese. |
| D-023.3 | Chocolate box (Q36) | Keep "Monster Choco", inside the shaded part of the lid only: bright yellow, one thin red outline, then one thin white outline. |
| D-023.4 | Strip wording and labels (Q37, Q38) | As drafted. |

## D-024: Title rows and settings panels in English only (locked, 2026-12-01)
The owner's ruling. Adds the `replace` use D-018.3 asks a ruling for; the sizes of D-021.6 for the settings panels are superseded.

| # | Topic | Ruling |
|---|---|---|
| D-024.1 | `title-rows`, `demo-rows`, all `config-` panels | The Japanese goes; only the English stays. |

## D-025: Sketchbook drawings (locked, 2026-12-01)
The owner's ruling for S13.

| # | Topic | Ruling |
|---|---|---|
| D-025.1 | Diary drawings with Japanese | The English is **added beside the Japanese**, which stays (D-018). The English-only rulings (D-021.2, D-022, D-024) do not extend to the drawings. |
| D-025.2 | Day headers (day_01 to day_31) | The same: English beside the Japanese. |

## D-026: The purse's money sign (locked, 2026-12-01)
The owner's ruling: the sign after the amount in the desk purse's bubble becomes "¥", and it stands directly in front of the number ("¥80"; `asm/purse.asm`).

## D-027: The catch screen's unit (locked, 2026-12-02)
The owner's ruling: on the fishing catch screen the Japanese unit after each size goes, and only "cm" stays (`replace`, the use D-018.3 asks a ruling for; textures/en/maps.toml, map-fish-cm). The diary entries' units are not covered (QUESTIONS.md Q42).

## D-028: QUESTIONS.md batch 8 and the S12 gallery review (locked, 2026-12-02)
The owner took the recommendations on Q39-Q41 and asked for changes before S12 closes.

| # | Topic | Ruling |
|---|---|---|
| D-028.1 | Drum game labels, bait note, quiz stamps (Q39-Q41) | As drafted. |
| D-028.2 | Diary entry units (Q42) | English only, as the catch screen (D-027): "cm" and "mm" replace the Japanese units; the time of day keeps its English beside the Japanese. |
| D-028.3 | Drum game button help (`drum-help`, `drum-help-small`) | English only: the Japanese goes and the English stands where it was. |
| D-028.4 | Quiz stamps | "Correct!" / "Wrong!" run along the stamp's long side, at its angle. |
| D-028.5 | Closing S12 (Q43) | Option A: S12 closes now. The screens not seen in the game (drum game, bait note, diary cover in the clothes bag, first change of clothes, insect diary entries, a bug-sumo bout, swap notebook, Match mode's boards, tournament, Jumbo, magnifier, bottle return) are checked in S17. |

## D-029: Drawings left without English (locked, 2026-12-02)
The owner's ruling at the start of S13, on the two questions D-025 left open.

| # | Topic | Ruling |
|---|---|---|
| D-029.1 | Tiny lettering in the line art (nik_056, 061, 282, 284) | `skip`: decorative, the picture reads without it. |
| D-029.2 | Developer placeholder pages (nik_222, 223, 224) | `skip`: placeholders, probably never shown. |

## D-030: The drawings' English goes under the picture (locked, 2026-12-02)
The owner's ruling after the part 1 review: the English on the drawings (D-025.1) was too small to read. The translation of each drawing's own words is written **under the picture as a caption line**, in quotation marks ("Monkey? Bunny? Crocodile?"), in a rough pencil font in grey. The drawing and its Japanese stay untouched. How the line is drawn (a taller picture, or the game's caption text) follows from an in-game test.

| # | Topic | Ruling |
|---|---|---|
| D-030.1 | How (owner, 2026-12-03, after the PPSSPP tests) | The game's own caption: a second line `{color}"..."{/color}` after Boku's red sentence, drawn pencil grey (`asm/pencil.asm`), in the game's font. A taller picture does not work (the diary draws only the original rows). Quotation marks kept. The 10 free drawings with no caption get the grey line alone in their empty slot. |
| D-030.2 | Day headers | Darker: pencil grey 606060 (owner, 2026-12-02). |

## D-031: Fish dish card names drawn over the Japanese (locked, 2026-12-03)
The owner's ruling after the S13 part 3 review: the English dish names under the Japanese (size 9, in the white band) were too small. The English is drawn **over** the Japanese dish name, larger (size 13), on a soft semi-transparent white plate, so the Japanese shows faintly through. An exception to "English beside the Japanese" for these 29 cards only (`textures/en/dishes.toml`). ffd16 is shortened to "Striped beakfish in Japanese gravy" to fit one line.

## D-032: Map signs (locked, 2026-12-03)
The owner's ruling at the start of S13 task 3 (field map backgrounds).

| # | Topic | Ruling |
|---|---|---|
| D-032.1 | How | Keep as much of each original sign visible as possible. English beside the Japanese where the piece has room; **over** the Japanese only when it really has to be. |
| D-032.2 | Whether | Weigh each sign: one the player does not need (a name the dialogue already gives, decoration) may stay untranslated, with the reason in its spec (`skip`). |
| D-032.3 | Tiny lettering | Only lettering a player can read at game size is translated (price tags, packaging, small posters are skipped), as D-029. |
| D-032.4 | The fansub standard (owner, 2026-12-03) | Follow good typesetting fansubs: any sign a Japanese player can read and gets information or flavour from gets English, even when the dialogue also gives the name (shop and place names, notices, posters with content, road markings). Skipped: lettering too small or blurred to read, packaging, spines, shelf labels. Placement as D-032.1. The list: Yoshida's shop front, its game and croquette posters, the post office, the island welcome board, the road's "slow", the beach board, the ferry company board, the toothbrushing calendar, the stairs note, the G07 door hint. |

## D-033: Cutscene stills (locked, 2026-12-03)
The owner's ruling at the start of S13 task 4 (`map_gz/M_I*` stills). D-032 applies to the rest.

| # | Topic | Ruling |
|---|---|---|
| D-033.1 | The production credit (I37) | The Japanese credit stays untouched; an English line goes under it: "Produced and copyrighted by Sony Computer Entertainment Inc." (company name exact, nothing added). |
| D-033.2 | The Rubber-Monster poster (I31) | Only the headline gets English; the 30 small names stay as drawn (the game names them in the Rubber-Monster list). |
| D-033.3 | The door sign (I27) | The English goes on the door beside the paper, in the sign's red marker; the Japanese stays fully visible. |

## D-034: 3D sea signs (locked, 2026-12-03)
The owner's ruling at the start of S13 task 5 (`3dmap_gz/W*.arc`).

| # | Topic | Ruling |
|---|---|---|
| D-034.1 | How | The sea signs are tiny textures (32-128 px) filled with lettering, so the English goes **over** the Japanese at the same size, keeping each sign's paint, colours and board (an exception to D-032.1's "beside first"). The 32 px signs get one or two short words. |

## D-035: PSP menu pictures (locked, 2026-12-03)
The owner's ruling at S13 task 6 (`PSP_GAME/PIC0.PNG`, `ICON0.PNG`).

| # | Topic | Ruling |
|---|---|---|
| D-035.1 | PIC0 | The 6-line Japanese blurb is replaced by an English blurb in the same white rounded lettering; the Japanese logo stays (as D-001.5). |
| D-035.2 | ICON0 | Stays as it is: the logo is the game's identity and the icon is tiny. |

## D-036: S13 gallery and the could tier (locked, 2026-12-03)
The owner's ruling at the S13 gallery checkpoint (task 7).

| # | Topic | Ruling |
|---|---|---|
| D-036.1 | The S13 gallery | Approved as shown (diary, dish cards, map signs, stills, sea signs, PIC0), with the owner's review changes already made. |
| D-036.2 | The could tier | All three stay as drawn: the tissue box's product text (`musi/sumoeffectdata.bin.gzx[50][1]`, packaging as D-032.4), the 28 Rubber-Monster skins' embossed decals (4 designs x 7 colours, too small as D-029 / D-032.3), and the tiny lettering on the menu item icons (diary book, eraser cards, model-kit box). |

## D-037: Movie subtitles: song lyrics and the music-only movies (locked, 2026-12-03)
The owner's ruling at the end of S14 part 2, after the movie audio was transcribed (research/surfaces.md "Voice").

| # | Topic | Ruling |
|---|---|---|
| D-037.1 | Theme song lyrics | The sung theme song in mv01 (opening) and mv03 (ending) gets English lyric subtitles, our own rendering, styled apart from speech (fansub style). Lines the song already sings in English stay as sung. Speech (narrator, the train conversation) is subtitled as normal. |
| D-037.2 | mv02_1-5 | These five share one music-only track with no speech and no on-screen Japanese: they need no subtitles. The exit check's per-second screenshots confirm the overlay shows nothing there. |

## D-038: Voice clips with no text (locked, 2026-12-03)
The owner's ruling at S14 part 3, after the minigame and ending clips were transcribed and matched against the game text (research/surfaces.md "Voice").

| # | Topic | Ruling |
|---|---|---|
| D-038.1 | Bug sumo and eraser sumo | **Every clip with words gets a subtitle**, cheers included: the opponent kids and eraser rivals, the announcer's calls (also when the move strip already shows the move, since a call often adds a cheer) and the short cheers. Wordless clips (grunts, breaths) get none. |
| D-038.2 | Story clips with no text | The spoken day-32 ending clips and `005022_00` get subtitles; the wordless shared `700000_*` clips get none. |

## D-039: QUESTIONS.md batch 9 (locked, 2026-12-03)
The owner took the recommendations on [QUESTIONS.md](QUESTIONS.md) batch 9 (S14 part 4, voice and movie subtitles).

| # | Topic | Ruling |
|---|---|---|
| D-039.1 | Ending clip `VOX:320011_02` (Q44) | Keep the subtitle "...nothing is left." although the box says much the same (D-038.2). |
| D-039.2 | The fifth bug-sumo voice `musi000-018` (Q45) | Left unnamed (the speaker column is not drawn). |
| D-039.3 | "Push Boost" (Q46) | Kept for the call with no on-screen strip (oshi-kyouka), like "Footing Boost". |
| D-039.4 | Theme song lyrics (Q47) | The owner listens to the song with the overlay at the S14 exit; the `# UNSURE` lyric cues are fixed then. |


## D-040: the S14 movie watch (locked, 2026-12-03)
The owner watched mv03 with the overlay (S14 part 8): the subtitles look right as they are.

| # | Topic | Ruling |
|---|---|---|
| D-040.1 | The bus stop sign in the establishing shot (mv03 opening, mv01 close) | Gets a caption of what it mainly says (the stop's name and where the bus goes), as a `sign` cue: white at the top, apart from speech (bottom) and lyrics (yellow, top). The burned-in sign stays (D-007.4). |
| D-040.2 | Lyrics over the scrolling credits in mv03 (Q48) | Kept as is: no band behind lyric cues; they overlap only while a credit passes the top rows. |
| D-040.3 | Theme song lyrics (Q49, D-039.4) | The owner listened to mv01 and mv03 with the overlay: all lyric cues sound fine, no changes. Their `# UNSURE` notes become `# NOTE`s. |

## D-041: Movie staff credits get English captions (locked, 2026-12-07)
The owner noticed the burned-in staff credits in the movies (for example "Character Design" over the sky in mv01, the left-hand credit blocks over the town) have no English. Within D-007.4 (the burned-in Japanese stays, English goes on top through the overlay).

| # | Topic | Ruling |
|---|---|---|
| D-041.1 | Which credits | Every burned-in staff credit in mv01 and mv03 gets an English caption: the role and the names, as a `credit` cue timed to the credit on screen. |
| D-041.2 | Placement | Credit captions sit at the very bottom, one smaller line. While a speech cue is up at the same time, the speech moves up above the credit line. |
| D-041.3 | Names | Given name first ("Character Design: Mineko Ueda"). A reading Claude is not sure of gets `# UNSURE` for the owner's review. |
| D-041.4 | Several at once (owner, 2026-12-07) | A card or the mv03 roll with several roles up: one line per role, stacked at the bottom in the card's reading order, **at most 4 lines at once**. In the mv03 roll (162 roles, up to 7 on screen) a role's caption waits for a free line, so every role still shows, each for at least about 3 s. A line keeps its height while it is up. |

## D-042: Release legal points from the S15 payload review (locked, 2026-12-07)
Opus-REV reviewed the player payload (`build/payload/`, S15): no game bytes, pixels or Japanese text beyond D-006 and the copy-from-original ops. The payload now ships the TSVs without their `#` comments and carries `LICENSE` and `LICENSE-CC-BY-SA-4.0`. Three points were the owner's:

| # | Topic | Ruling |
|---|---|---|
| D-042.1 | pspdecrypt | **The release never ships pspdecrypt.** Players get it themselves; the patcher takes `--pspdecrypt PATH` or a copy next to the patcher, and the README says where to get it. |
| D-042.2 | Romaji in translator comments | The committed TSVs' comments must not quote the Japanese lines (romaji or song lyrics). **Before S17 they are rewritten as English descriptions** ("the pun on the fish's name"); a single word a note explains may stay. A lint check flags long romaji runs in comments. |
| D-042.3 | Lyrics sung in English | The theme song's own English phrases ("I want you baby, I need you baby, let's go") stay word for word in the subtitles (D-037.1): short, generic, and heard anyway. |

## D-043: S16 patcher run (recorded, 2026-12-07)
The owner's M5 checkpoint (PLAN-overview, S16). The owner patched their own ISO with the packaged patcher window (`boku4-patcher.exe` from `release/boku4-patch-0.0.0-windows.zip`, pspdecrypt copied next to it) and asked Claude to do the remaining checks.

| # | Topic | Result |
|---|---|---|
| D-043.1 | ISO from the window | SHA-256 `697c926c...`, identical to the dev patcher and the command-line exe; boots to English dialogue (`smoke`, 18 s). |
| D-043.2 | CSO from the window | Byte-identical to Claude's CSO from the same release; boots to English dialogue (`smoke`, 17 s). |
| D-043.3 | Editable reader | Claude changed one line in `reader --edit` (H06000:000:00), exported the edits file, reverted the repo, and patched with the file through the release's `boku4-patch.exe --translation` (the same `patcher.run` call as the window's "Custom translation" field). The edited line shows in game, wrapped as the reader's preview showed it. The window's field itself was not clicked. |
| D-043.4 | Version | The first release candidate is **0.9.0-rc1** (owner, 2026-12-07): `boku4.__version__` (payload manifest, zip name `boku4-patch-0.9.0-rc1-windows.zip`); the package version is its PEP 440 form `0.9.0rc1`. |

## D-044: C1 pre-publish cleanup (owner, 2026-12-07)
The owner accepted every recommendation of the C1 cleanup report (R1-R15; the report is local, in `work/cleanup-report.md`).

| # | Topic | Ruling |
|---|---|---|
| D-044.1 | History | Keep the full history. No filter-repo and no squash. A `git bundle` backup is made first, then `git gc --aggressive --prune=now` (the whole history packs to about 1.6 MB). |
| D-044.2 | Public identity | Keep `boku4-tl <boku4-tl@users.noreply.github.com>` (already on every commit). No mailmap. The `Co-Authored-By: Claude` trailers stay. |
| D-044.3 | Tags | The sprint tags (`pre-sNN`, `sNN-partN`, `sNN-done` and similar) stay local. Only `main` and release tags are published. |
| D-044.4 | Dead code | The verified-dead symbols and the empty verb-stub scaffolding are deleted. `states.HOUR`/`MINUTE` stay as layout documentation. `tools/mutation_kills.py` and `glyphocr.py` stay (documented, reproducible). |
| D-044.5 | Archive | Finished review files move from `translation/en/review/` to `docs/archive/reviews/` (`joke-review` reads them there). Answered questions move to `docs/archive/questions-answered.md`; `QUESTIONS.md` stays as an empty stub. `research/surfaces.tsv` stays where it is, because `lint` reads it; its stale texture and movie rows are brought up to date instead. |
| D-044.6 | Docs | Stale forward-looking text and wrong numbers in `research/` and `docs/` are fixed; nothing is deleted. TECHNICAL.md gets a short glossary of the project's working terms (sprints, parts, tiers); "V1" becomes "a later release". |
| D-044.7 | Root files | `.gitignore` additions, neutral paths in `local.example.toml`, stale lines fixed. The publishing guards (CLAUDE.md section 2, `.claude/settings.json` denies, `.githooks/pre-push`), README release wording, `release.yml`, CONTRIBUTING and a third-party notice wait for S17. |
| D-044.8 | PNG metadata | The Photoshop XMP block is stripped from `textures/en/layers/*.png` (pixels unchanged). Older copies stay in history (D-044.1). |
| D-044.9 | Local disk | Old ISOs and finished-sprint scratch in `build/` and `work/` are deleted (about 28 GB, including the optional voice wavs, movie sheets and orphaned state sets). The owner's PSDs in `work/s13/manual/` are copied to `_private/` first. |
| D-044.10 | status.tsv | Stays as it is. |

## D-045: S17 sign-off (owner, 2026-12-08)
The owner read the S17 sign-off report (local, `work/s17/gallery/SIGNOFF.md`) and signed off on v1.0, with its two findings fixed as recommended.

| # | Topic | Ruling |
|---|---|---|
| D-045.1 | Sign-off | v1.0 ships after F1 and F2 below. The screens still unseen ship on their evidence (the report's list); player reports fix them in a v1.0.x. |
| D-045.2 | F1: the diary cover's class label | The name strip on the cover (name entry and the save/load screens) keeps its printed label; a small "Grade 4" and "Class" caption is added in the hand-drawn font, as on the cutscene stills (D-032). |
| D-045.3 | F2: the A11000 sign | The "Screwdriver / Hammer" board gets an English overlay in the style of the C08 banners (English on the board, the arrow kept), in every lighting variant of the map. |
| D-045.4 | Version | The release is v1.0.0. |

## D-046: S18 carried items (owner, 2026-12-09)
The items S17 left unruled, decided at the start of S18.

| # | Topic | Ruling |
|---|---|---|
| D-046.1 | Romaji in docs | The romaji quotes in `translation/en/glossary.md` and `bible.md` are rewritten by hand as English descriptions, as D-042.2 did for the TSV comments. The lint check is not extended. |
| D-046.2 | CHD | CHD output is tested before release with the owner's `chdman.exe`, in PPSSPP. It ships only if it boots and plays. |
| D-046.3 | CI | `release.yml` becomes dispatch-only and builds the program without the payload. Release zips are built locally. |
| D-046.4 | Credit polish | Done before publishing (S15 handoff 3): baseline-aligned credit lines, mv01 captions moved off the burned-in corner names, the `movie-sheets` credit kind. The build changes, so v1.0.0 is rebuilt and released again. |
| D-046.5 | Audit hardening | Done before publishing (S15 handoff 6): an exact check of short EBOOT data runs against the base ELF, and a recorded sign-off per payload PNG. |

## D-047: Publishing on GitHub (owner, 2026-12-07 to 2026-12-09)
Rulings for S18, the publishing sprint. D-001.2 is superseded.

| # | Topic | Ruling |
|---|---|---|
| D-047.1 | Where and who | The repo is `github.com/boku4-translation/boku-psp4`, under a free GitHub organization the owner created (2026-12-09), not a personal account. Claude does the work; every push, release, visibility or settings change needs the owner's yes in chat (CLAUDE.md section 2). The pre-push hook is removed. |
| D-047.2 | README screenshots | The front-page README may show screenshots of the English build, as the PS1 project does (owner, 2026-12-07). **The only game pixels in git:** the PNGs in `docs/screenshots/`, small at native 480x272 with metadata stripped, each listed in `audit-allow.txt` and `audit-disc-allow.txt` with a comment pointing here. They never go into the payload, and `audit payload` stays strict. |
| D-047.3 | Charity note | The project takes no donations (no Sponsors, FUNDING.yml or buttons). The README (a Support section after the credits), the release notes and the announcement drafts carry the owner's wording, inviting a donation to Animal Refuge Kansai (ARK) or Animal Rights Center Japan (ARCJ) instead, with links to their own donation pages only, no logos, no comment on the game's content (owner, 2026-12-08). |
| D-047.4 | Outside contact | Messages to the PS1 project, obskyr and Hilltop, and an announcement post, are drafted by Claude and sent only by the owner, if at all. |
| D-047.5 | S18 close (owner, 2026-12-09) | S18 ends after the release. Not done, by the owner's choice: the hand-run macOS/Linux workflow, the outreach message drafts and the announcement draft (the owner posts on Reddit themselves). |
