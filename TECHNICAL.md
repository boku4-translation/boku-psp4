# TECHNICAL

## Layout
```
boku-psp4/
  src/boku4/      CLI (cli.py) and library:
                    config.py (local.toml), doctor.py, audit.py (pre-commit gate, disc-match index)
                    iso.py, dfi.py, containers.py (formats: see research/containers.md)
                    importer.py (`import`), build.py (`build`), ppsspp.py + emu.py (`emu`)
                    prx.py (PRX parse/relocate/static), eboot.py (EBOOT pipeline: research/eboot.md)
                    font.py (atlas, sheets, glyph table), glyphocr.py (template OCR), textscan.py (heuristic
                    string scan, superseded by events.py) - research/glyphs.md; smoke.py (`smoke`) - research/harness.md
                    events.py (map event layout, text splice writer), textcodec.py (text notation),
                    extract.py (`extract`, `build --text`) - research/event-bytecode.md
                    systext.py (system-text surfaces S08: registry, readers, patcher, gate) - research/surfaces.md
                    scriptpack.py (`script-pack`: game-order script, scene/day table) - research/surfaces.md
                    latinfont.py (`font`: our Latin font, charmap, widths, atlas injection), vwf.py (layout
                    mirror: wrap, pages, render) - research/renderer.md
                    translation.py (translation/<lang>/ files, `tl-init`, `build --lang`) - docs/translation-format.md
                    tim2.py (PIM2/TIM2 codec), textures.py (`textures`: overlays) - research/textures.md, docs/texture-format.md
                    lint.py (`lint`), reader.py (`render`, `reader`), states.py (`states`: warp savestates), sweep.py (`sweep`) - research/harness.md
                    payload.py, patcher.py, cso.py, tldata.py, edits.py, readedit.py (S15); gui.py, release.py, frozen_main.py (S16) - docs/payload-format.md
  asm/            armips patches (our bytes only): main.asm (entry), macros.asm, hello.asm, vwf.asm, shade.asm, pagetime.asm, numbers.asm, choice.asm, nameentry.asm, ebtext.asm, menus.asm, qixmenu.asm, shopmenu.asm, bubbles.asm, guides.asm, ctrl.asm, sumo.asm, prompts.asm, purse.asm, catch.asm, pencil.asm, subs.asm
  translation/     glyphs.tsv (glyph table, the only CJK file: D-006); layout.toml (textbox metrics);
                    en/ translation TSVs: dayNN.tsv, any.tsv, sys-<code>.tsv, status.tsv, locked.tsv (ids and our English only);
                    bible.md, glossary.md, style-guide.md, checklist.md (translator guides)
  textures/en/    texture specs and our own PNGs (S12+)
  font/           our Latin font: latin.txt (glyphs + widths), compose.tsv (accents), charmap.tsv (char -> cell);
                    overlay/ the texture fonts (SIL OFL 1.1, licences next to them)
  research/       reverse-engineering notes
  tools/          dev helpers (none yet; the PPSSPP harness is src/boku4/ppsspp.py)
  tests/          pytest; rules in .claude/rules/tests.md
  docs/           contributor docs (translation-format.md, adding-a-language.md, contributing-translation.md,
                    payload-format.md, texture-format.md, testing-learnings.md) and README-player.md (the release README)
  packaging/      PyInstaller spec for the patcher (S16); .github/workflows/release.yml (after publishing)
  .githooks/      pre-commit (audit --staged), pre-push (publishing ban)
  local.example.toml   template for the gitignored local.toml (tool and ISO paths)
  audit-allow.txt      binary allowlist for the audit
  audit-disc-allow.txt exact files (path and SHA-256) the disc-match check skips (D-019)
  audit-cjk-allow.txt  CJK allowlist (only translation/glyphs.tsv, D-006)
```
Gitignored: `disc/` (`boku4 import`: `iso/` and `cdimg/` file trees, `manifest.tsv` hashes, `fingerprints.npy` audit index), `work/` (scratch and caches), `build/`, `release/`, `local.toml`, `CLAUDE.local.md`, `.claude/settings.local.json`, disc images, ELF/PRX/BIN files.

## Project terms
- **Sprints S00-S17:** one working session each (some run in "parts"); the sprint briefs are private, PLAN.md is the public summary.
- **Part N:** a mid-sprint break; a long sprint continues as "S09 part 2" and so on.
- **IDs in PLAN.md:** S = sprint, M = milestone, T = test trim (mutation testing), J = joke review, C = cleanup (C1 is the pre-publish cleanup).
- **D-NNN:** an owner ruling in DECISIONS.md (D-NNN.N is one row of it).
- **Opus / Sonnet:** the model tiers that did the work: Opus for reverse engineering, translation and review; Sonnet for mechanical work.
- **Status ladder:** `todo`, `doing`, `done`, `blocked`, `cut` (PLAN.md); translation rows go through their own states (see docs/translation-format.md).

## Status
| Area | State | Sprint |
|---|---|---|
| Repo, guardrails, `doctor`, `audit --staged` | done | S00 |
| PPSSPP 1.20.4 portable, armips, pspdecrypt, vgmstream | installed (local) | S00 |
| WSL2 and mutmut | pending: owner deferred (D-003) | T1 |
| Disc-match check in the audit (64-byte runs) | done (live once `disc/` is imported) | S01 |
| `import`, ISO/DFI/gzip/gzx/OFS3 readers and writers | done | S01 |
| `build --null` (byte-identical), `build --recompress` (boots to title) | done | S01 |
| `emu`: boot, window capture, thumbnail compare | done | S01 |
| EBOOT: decrypt (pspdecrypt), static base + 128 KB free space, armips, patch records, `build --eboot` | done; hello patch skips the boot logos | S02 |
| Font atlas decode, `render-font` sheets (+ `--ocr`), glyphs.tsv (99.68% labeled, text-checked) | done | S03 |
| Harness: memory read/write, buttons, savestates (saved through the File > Save state menu command, loaded with `--state=`; the F2 hotkey stopped working in S07), `smoke` (RAM-detected first dialogue) | done; Windows only | S03 |
| Map event data: layout, opcode lengths, `extract` (22,373 texts, 3,869 unique), splice writer, `build --text` | done; null round-trip byte-identical on all 471 event slots; a longer line and moved strings display in PPSSPP | S04 |
| `smoke --advance N` (press on through more strings, capture each) | done | S04 |
| Second font `sysdata.bin[3]` (the dialogue font; same cells as def_font plus 0x625-0x770), glyphs.tsv extended to 0x770 | done; all 228 extra cells used in map text proofread in context | S05 |
| Text surface inventory (`research/surfaces.tsv`): 25 groups, all with a path in; texture triage | done; open: name-entry keyboard, fragment-built text, vertical sumo captions, movie credits | S05 |
| `script-pack` (game-order script `work/script-ja.txt`, `work/text/scenes.tsv` with day/voice/dup) | done; day placement approximate until the day variable is decoded (research/surfaces.md) | S05 |
| `translation/layout.toml` (measured dialogue metrics) | done for the Japanese box; English box is S06 | S05 |
| Renderer RE (research/renderer.md); `asm/vwf.asm` (horizontal dialogue, per-cell advance, blank cells); English box in layout.toml | done; English and accented text display in PPSSPP (3 full rows, 198 glyphs) | S06 |
| Latin font (`font/`, `boku4 font [--inject]`, 326 glyphs), `build --font`, layout mirror `vwf.py` (wrap/pages) | done; voiced-line display time and the 0x8002 parameter move to S07 | S06 |
| Dialogue look (D-008): bold outlined glyphs with split palettes, horizontal shade band (`asm/shade.asm`) | done; checked in PPSSPP | S06 |
| `boku4 vwf-check` (30 rows, mirror `vwf.draw` vs PPSSPP at 1x, pixel for pixel), `boku4 dis` (Allegrex madd/msub/max/min shown, not a stop) | done; passes (worst difference 1) | S06 |
| Page timing RE (0x8002 N = page time in 1/60 s; the last page ends at voice end); `asm/pagetime.asm` (a reading minimum per timed page) | done; checked in PPSSPP (long pages outlast short clips, a press still skips) | S07 |
| Effect tags in the notation (`{color}`, `{num:...}`), research/text-effects.md, the visual-fidelity rule in CLAUDE.md | done; typewriter pacing open for V1 | S07 |
| `translation/en/` format, `tl-init` (3,929 id-only stub rows), `build --lang en [--fill id]` | done; the stub build boots and shows each line's id | S07 |
| System events (`sysdata.bin[14]`, 112 texts) in `extract`, `build` and `script-pack` as map `SYS14` | done; null round-trip byte-identical (472/472) | S07 |
| `lint` (ids, status, encodability, fit, pages, effects, added content, locks; lists every surface), `render`, `reader` (local HTML) | done; checked on planted faults | S07 |
| `states` (base after the opening, one warp state per day 1-31, `--check`); game state +0x1C = day | done; `states --check` 31/31 load with their day; endings and per-day event checks open | S07 |
| Charmap step (c) from all glyph-text surfaces (121 kanji cells, zero uses anywhere); docs/adding-a-language.md | done | S07 |
| System text (S08): 33 surfaces (diaries, submenus, menu lists, sumo lists, qix, AQ quiz) in `extract`, `script-pack` (`== System ==`), `tl-init` (`sys-<code>.tsv`), `build --lang` (S strings wrap to a section's `max_px` in `layout.toml`, L items never; no pages; `--fill id` stubs like `[8:12]`) and `lint` | done; `extract --check` null round-trip byte-identical on all 33 plus grow/shrink stress; every menu reachable on day 1 plus the 50-yen game and the AQ quiz seen in PPSSPP (exit-gate sweep, owner-approved 2026-11-26) | S08 |
| Choices (op 0x24, EBOOT presets fix the option count) in `work/text/choices.tsv`; built unwrapped, `lint` checks the row count. Number fields as one `{num:var}` tag; `asm/numbers.asm` (Arabic digits) | done; `asm/choice.asm` makes the choice box horizontal (all five builders, English preset boxes, cursor on rows, up/down keys), `lint` checks rows against `[choice] max_px`; checked in PPSSPP on test ISOs (presets 14, 15, 16, 17, 19 flag 1) with a number field (Arabic digits) | S08 |
| `sysdata.bin[15]` = the punctuation-form map (not line breaks); `boku4 font` refuses charmap cells in it | done | S08 |
| Story bible, glossary, style guide, checklist (`translation/en/*.md`), QUESTIONS.md batch 1 | done; batch 1 ruled (D-009), batch 2 ruled (D-011) | S08 |
| System text translated: 2,579 rows reviewed (Opus-TL x3, Opus-REV); `# JOKE` notes, joke inventory in the bible, Horse-face locked (D-010); `max_px` per surface from the Japanese widths | done; diary help box and diary captions (218 px, 4 rows) checked in PPSSPP; desk submenus swept (`boku4 menus desk-fish/-food/-item/-insect/-medal`, gates poked): item and fish description boxes take 3 rows (`asm/menus.asm`), fixed-x menu pieces use `{empty}`; eraser bios seen (`desk-eraser`, slots poked through a pointer chain): rows moved in `asm/menus.asm`, `max_px` 136, 6 rows; dark menu text draws **plain twins** (no bold or outline, light smoothing: research/renderer.md "Plain twins"), `plain = true` sections wrap with twin widths; config seen (`desk-config`: fixed-x pieces "5" and "N","E","W" joined with `{empty}`); diary captions `plain = true`; name-entry prompts seen (NENT `max_px` 320, states `en-nameentry`/`en-nameconfirm`); a row on a group's first member always defines the group, other rows override only their own id, whatever the file order (`translation.split_overrides`, build and lint); exit-gate sweep sheet done for every menu reachable on day 1. Title tabs "Fishing Gear" and "Settings" widened (piece and fill lists in EBOOT data, `asm/menus.asm`), the medal grid's left column moved 4 px so "Rubber-Monsters" clears its divider; seen in PPSSPP. AQ password quiz seen on a test ISO: its character lines are copied into the secret-base events' dialogue texts, which `build` pads to fit (no bound in the game's copy); the answer index (each block's last item) is no longer a text; AQ `max_px` 448. The qix strings are not checked yet. Latin cells keep a clear border (no bar after line ends under upscaling: research/renderer.md "Cell borders") | S08 |
| Menu centring: `[system.<CODE>] centre` puts a `0x8040+n` marker before each line; `vwf_centre` (asm/vwf.asm) re-centres it on the Japanese width | done for the diary help (DIAL child 2), checked in PPSSPP; other centred menus get `centre` as the sweep finds them | S08 |
| Name entry (D-007.3): NENT surface (prompts, key rows), Latin keyboard (2 pages, KEY marker `vwf_key` draws keys on the fixed grid), save-title UTF-8 slots from the key rows (`asm/nameentry.asm`) | done; keyboard and typing checked in PPSSPP; the save title in the PSP dialog not seen yet; the typed name on the diary cover is a texture (S12) | S08 |
| EBOOT text: 26 fixed strings in the EBOOT image (`EBOT` ids: 6 save-dialog UTF-8 strings, 19 beetle names, the glyph Yes/No) in `extract`, `script-pack`, `tl-init`, `lint` (byte budget, `%d`/`%s` order), `build --lang` (`build/ebtext/ebtext.asm` via `asm/ebtext.asm`; the beetle names moved to free space and their pointer table repointed, so no condensing) | done; translated in `sys-ebot.tsv`; byte-checked in the patched ELF, not seen in the PSP dialog yet | S08 |
| 50-yen game (qix): start path RE (system function 5, proc table entry 21 `Bn4Qix`); the coin picker (fn 0x74, QIXM) made horizontal by `asm/qixmenu.asm` (rows, hand left of the row, keys remapped); the PRX's 31 Shift-JIS strings settled as never shown (`lint` lists them so) | done; picker, pause ("Paused") and quit (Yes/No) seen in PPSSPP on a test ISO (`work/s08/probes/qix_iso.py`); side panels and manual card are textures (S12) | S08 |
| `lint` dash warning (D-014) and `--stats`; `status --set` verb; `render` draws `?` for a character with no glyph and logs one line per row; the added-content number check reads kanji numerals and full-width digits | done | S09 |
| Whole-game English draft (D-007.2): all 3,930 map rows in `day01..day32.tsv` and `any.tsv` at `drafted` (9 Opus-TL batches in game order, each with the full script pack loaded), placement notes on every unplaced scene; bible Callbacks and Jokes tables per day, glossary, QUESTIONS batch 4 ruled (D-015) | done; lint 0 errors (7 explained warnings), `render` 6,584 rows, `build --lang en` boots; first dialogue of 22 day states captured in English (the other 9 states wake in the world map). Day states must be remade from the build under test (stale `work/states/` from the null ISO crash or show Japanese). Not yet reviewed (S10) | S09 |
| Independent review of the whole map draft (D-007.2): `docs/archive/reviews/s10-*.tsv` (`id file category severity current proposed reason`, no Japanese), 9 batches with the full pack loaded (r1-r7, deeper passes r2b/r3b); ending selection RE in research/endings.md | done: 359 flags (7 must, 47 should, 305 nit; 243 of the nits are extra ` // ` page breaks); no row changed yet, S11 resolves | S10 |
| `states` keeps one set per ISO in `work/states/<iso-stem>/` with `manifest.json` (ISO path, size, mtime, sha256); `states --check` and `sweep` refuse a set made from another ISO and print the rebuild command. New `sweep` verb (`--iso`, `--days`, `--out work/sweep/`): loads each day state, walks and presses circle until the RAM dialogue detector fires, writes `dayNN.png` and a labelled `sheet.png` (+ `sheet_partN.png`), lists days with no dialogue | first run on `build/boku4-en.iso`: 19/31 days reach dialogue (no dialogue: 1, 2, 5, 10, 11, 13, 16, 17, 19, 21, 23, 24); needs Pillow (dev dependency) | S10 |
| `lint` page-break rule (S11): warns when a row has more ` // ` than its Japanese has `{p:N}` and the English fits the Japanese page count without them (fewer breaks are fine: English page times come from length); counted as "page breaks" | done; 279 rows whose Japanese has no `{p}` fixed mechanically, 146 rows with some `{p}` go to the S11 resolvers | S11 |
| S10 flags resolved (S11 part 1, Opus-TL x6 with the full pack): every flag in `docs/archive/reviews/s10-*.tsv` carries a `resolution` column (all fixed; FOOD dash frames dropped, G03000:015 branches settled from the bytecode, A03000:016:09 said to Ultra); page breaks matched to the Japanese `{p}`; "kiddo" kept only where it teases (D-009.4); yappari and hedges restored; placement notes dated from the scenes; Day 17/24/26 rows moved out of day16/day19/any.tsv; bible and glossary follow | done; 6,507 rows `reviewed` (all map text and sys), 75 sys rows (NENT, EBOT, FOOD:005, TRAD) still `drafted`; lint 0 errors, 3 explained warnings; render, sweep, consistency review and locks are S11 part 2 | S11 |
| `lock` verb (S11): `boku4 lock --ruling D-xxx [--from file.tsv] ids...` adds rows to `locked.tsv` with the digest of their current wording; lint then errors on any change | done | S11 |
| S11 part 2: the 75 S08 sys rows reviewed; whole-game consistency review (`review/s11-consistency.tsv`, 25 flags fixed); 190 catchphrase and stock-line rows locked (`review/s11-locks.tsv` -> `locked.tsv`, D-009.8, D-015.3); all rows `rendered`; states and sweep on the final `build/boku4-en.iso` | done; sweep 20/31 days reach dialogue, all English in the box; the ending check in PPSSPP is open (research/endings.md: override byte found, the day-31 state does not reach the last-morning event); owner spot-check pending | S11 |
| `play` verb (S11): `boku4 play DAY [--iso]` opens PPSSPP on the day's warp state of the matching set for a person to play, blocks until the window closes, copies F10 screenshots (Screenshot key mapped to F10 in controls.ini; F12 is the debugger toggle) to `work/play/` | done; checked on day 4 of `build/boku4-en.iso` | S11 |
| Map menu lists (S11 part 3, missed by S05): map child 10 line lists as 5 system surfaces (SHOP, TURI, KIGA, TAIK, HINT: 76 texts, 56 rows; one source map each, the rest byte copies, `systext._maplist`); the shop's "What will you do?" choice made horizontal by `asm/shopmenu.asm` | done; `extract --check` null and stress ok; shop choice and buy screen seen in English in PPSSPP on a test ISO (`work/s11/probes/shop_iso.py`); bottle-return screen not seen; the fishing and clothes prompts still draw vertically (call sites in research/surfaces.md, S12) | S11 |
| Word-order pass (S11 part 3, D-016.2): six Opus-TL batches over all English, 158 rows reordered or made plainer (`docs/archive/reviews/s11-wordorder-w*.tsv`); the 56 map-menu rows reviewed | done; all 6,640 rows `rendered`; lint 0 errors, 3 explained warnings; tag `m2-text` | S11 |
| Joke review (J1, D-017): three Opus-REV humour reviewers with the full pack (`docs/archive/reviews/j1-r1..r3.tsv`, 386 items, 15 flattened jokes fixed, 168 new jokes added to bible section 7); `boku4 joke-review [--reviews glob] [--extra md]` writes `work/joke-review.html` (local); joke-name locks `translation/<lang>/joke-names.tsv` (`term ids ruling`, id ranges allowed): `lint` errors when a term leaves one of its rows, `--stats` counts them | done; 43 terms over 157 rows; all 6,640 rows `rendered`; lint 0 errors, 3 explained warnings; 42 tests | J1 |
| Mutation testing (T2, D-003 fallback): `uv run --with cosmic-ray --with pytest-cov python tools/mutation_kills.py OUT [--jobs N] [modules]` takes the mutant list from cosmic-ray, applies each mutant in its own repo copy and runs only the tests that cover it (pytest-cov contexts, `COVERAGE_CORE=ctrace`), recording which tests kill it | done; counts and findings in [docs/testing-learnings.md](docs/testing-learnings.md) | T2 |
| Texture pipeline (S12 part 1, D-018): codec for every 32-bit PIM2/TIM2 (byte-identical round trip), overlay typesetter (`textures/en/*.toml`, OFL fonts in `font/overlay/`), palette-safe encoder, checks (ink inside its rectangle, exact pixels outside the overlay), `textures [--gallery] [--dump]`, applied by `build --lang`, diary second copies included; the game reads sprite sizes live, so sprites can be widened without code | pilot done: title subtitle, 10 field prompts, 2 desk labels, 3 fishing button guides, 2 hint memos, 1 sumo brush strip. Seen in PPSSPP: title, the Close prompt, the desk labels, the guides, both memos (shown through diary slot 0 on a test ISO). Not seen in game: the sumo strip and the other 9 prompts. Pilot approved (D-020) | S12 |
| Texture batch 1 (S12 part 2): auto-packed atlases that may also grow in width and past a power of two, `beside`/`below`, redrawn bubbles (`asm/bubbles.asm`, D-020.3), `[[layout]]` moves, the diary-cover key sheets (`replace`, D-007.3), `asm/guides.asm`, `asm/ctrl.asm` | 57 textures. Seen in PPSSPP: title rows, name entry and cover name, desk, insect set and diary bubbles, all guides of the desk menus, config, rigs, erasers, medals, the controls help (its missing letters fixed). Not seen: the fishing log's numbers, save/load, memories, favourites, the sumo screens' guides, hint memos 072-221, the 50-yen notes and manual, the voice badge, the secret map. Sumo and eraser-sumo UI, brush strips and the vertical prompts are part 3 | S12 |
| Texture review (D-021): button guides and field prompts in English only (`guide`, the original icon kept), WIN/LOSS, the Rubber-Monster poster, larger panel, sign and note text; `draw_text` draws only the text's own area (same pixels, the poster would take minutes otherwise) | done; 58 textures. Seen in PPSSPP: guides of the desk menus and name entry, the Close prompt, WIN/LOSS, rigs, settings, title, poster with all 31 owned. Not seen: the other 9 prompts, the sumo guides, memo 076, the 50-yen notes | S12 |
| Texture batch 2 (S12 part 3): both sumo games (`textures/en/sumo.toml`, `eraser-sumo.toml`): bubbles, labels, signs, boards, guides, badges, and about 200 brush strips whose English comes from the translation rows (`strip`, `strips`, `cells`, `fold`); window-layout forms `prepare` and `eraser`; plates and strip places in `asm/sumo.asm`; leftovers (magnifier, Jumbo, tournament chart); map-menu button guides (`textures/en/maps.toml`, `maps`); vertical prompts (`asm/prompts.asm`); text drop shadows no longer cover the text (`vwf_shadow`, research/renderer.md "Drop shadows") | 91 textures. Seen in PPSSPP: the bug-sumo base (bubbles, yellow UP bubbles, signs, notebook), the eraser game from the ring to the result ("WINNER" and a name strip), its select screen. **Not seen:** every bug-sumo bout strip and plate, the score and move names, the "in use" badges, Match mode's boards, the swap notebook's pages, tournament, Jumbo, magnifier, the eraser bout number and draw strip, the map-menu guides, all four prompts (their patched words were compared with the originals) | S12 |
| Speech bubbles in English only (D-022): 53 bubbles and labels redrawn (`label`), the text fitted to the bubble | Seen in PPSSPP: desk, the insect set's cage and box, diary, bug-sumo base (white and yellow), eraser sumo. Not seen: the other insect-set bubbles, Jumbo, tournament, "In Use" / "Used", "New Move!" | S12 |
| Title rows and settings panels in English only (D-024): `panel` rebuilds the clean background from the eight panels | done; seen in PPSSPP: title menu, every settings panel with its highlights and the dimmed tank (the demo rows use the same drawing and were not seen) | S12 |
| Diary pages (S13, D-025, D-029, D-030): `textures/en/diary.toml`, the 31 day headers ("August N" in pencil grey above the date); the 35 drawings with Japanese keep their art untouched and get a grey quoted line under Boku's red caption (`sys-diac.tsv` `{color}` rows; `asm/pencil.asm` makes the second text colour grey); the 10 free drawings with no caption fill their empty DIAC child (`systext.blank_slots`, `Ofs3` appends it); 7 drawings `skip` (D-029); `textures --only TEXT`; fish dish cards (part 3): `textures/en/dishes.toml`, the 29 cards get the English name (DIAC:018-046 wording) over the Japanese on a semi-transparent white plate (D-031); the codec reads `BUW` sprite tables (14-byte records; 641 pictures, 607 of them map atlases), so each card takes palette 1 from its own table; field map backgrounds (part 4, D-032): all 494 atlases surveyed, 11 signs in English under the fansub standard (D-032.4; `textures/en/backgrounds.toml`, 38 assets in 28 atlases, every lighting variant with its colours scaled to that light; the toothbrushing calendar, post office and stairs note are hand-drawn layers by the owner, `textures/en/layers/*.png`, from PSDs in `work/s13/manual/`; an asset's `tint` puts one layer into each variant's light); cutscene stills (part 5, D-033): all 87 `M_I*` atlases (68 unique) surveyed, 11 signs in English (`textures/en/stills.toml`, 38 assets in 34 atlases: diary cover, toy shop, Nanohana awning, no-entry sign, door sign, map board, eraser poster headline, the 1959 photo, treasure map whole and torn, treasure note, the production credit); 3D sea signs (part 6, D-034): the codec reads 16-bit (5551) CLUTs, all 1216 `3dmap_gz` pictures (205 unique) surveyed, 8 sign textures in English over the Japanese (`textures/en/sea.toml`, 32 copies in the W01-W03 arcs: welcome board x2 sizes, tunnel/Safety First board, Machida Works, Kazenoura Shipping x2, shipyard, quarry; asset keys `grime` and `light` age a sign or give it the original's light); PSP menu picture (part 7, D-035): `[[png]]` tables put text on ISO PNGs outside cdimg0 (`textures/en/xmb.toml`: PIC0's blurb in English, logo kept; ICON0 unchanged), written by `build` through `iso.rewrite`; gallery approved and the could tier left as drawn (D-036); **not seen in game** (G07 warped to, but its hint shows only during the door event) | Seen in PPSSPP on the day-1 page (again at the S13 end, s13 ISO): "August 1", the day-1 caption, a grey test line, and a filled entry (pointed at by a RAM poke) drawn grey and wrapped. **Not seen:** the real drawing pages (need later days); that the free drawings' pages use caption index = drawing index (all other drawings do); a dish card (the FishFood task ran by injection on the field but drew nothing there) | S13 |
| Map-menu pictures (S12 part 4): drum game, fishing unit and bait note, diary cover, quiz stamps (`textures/en/maps.toml`; `maps` also takes a list and works on `[[layout]]`); diary entries' time of day and units; catch screen and diary entry places (`asm/catch.asm`); `boku4 warp MAP` | done; gates pass. Seen in PPSSPP: fishing from prompt to catch screen (its words overlapped: fixed; unit English only, D-027), the fish diary entry, the quiz with its "Wrong!" stamp, the toothbrushing prompt, three field prompts; `boku4 warp` run. **Not seen:** the drum game, bait note, diary cover in the bag, clothes prompt, "Correct!" stamp, insect entries (QUESTIONS.md Q43) | S12 |
| S12 review fixes (D-028): drum help and diary units English only (`patch` takes a list), quiz stamps along the stamp, the eraser sumo's Practice / For Keeps box 28 px wider (`asm/sumo.asm`), plain twins rearranged so no descender stands over a glyph (`latinfont._stack_clear`) | done. Seen in PPSSPP: both quiz stamps, the fish diary entry ("10.6cm", no marks over "p"), the widened box, an eraser bout (guides, score, WINNER strip). Not seen: the drum game, a bug-sumo bout (needs bugs in the cage) |
| Whisper env (S14 part 2): `tools/whisper/` (pyproject, lock, `transcribe.py`), separate from boku4 and run as a subprocess; reads 16-bit WAVs itself and resamples to 16 kHz (scipy). `boku4 whisper [--kind K,...] [--limit N]` transcribes the distinct sounds of the given `clips.tsv` kinds into `work/voice/whisper.jsonl` (resumable) | done: large-v3 float16 on the RTX 5060 (CUDA), 8 voiced clips in 9 s, transcripts match their game lines (character similarity 0.67-0.94); voice-only, bank-only, BGM and movie sounds transcribed (904 sounds, 19 min); findings in research/surfaces.md "Voice" | S14 |
| Sound decode (S14 part 1): `boku4 voice [--only TEXT]` decodes every SGXD bank under `cdimg/sound` with vgmstream (subprocess) into `work/voice/wav/`, one wav per distinct PCM, and writes `work/voice/clips.tsv` (bank, index, name, seconds, sha1, wav, kind, joined text); banks with unnamed streams are named `<bank>_<index>`; the movies' ATRAC3+ tracks are pulled out of the PMFs and decoded too (kind `movie`, `voice.pmf_audio`) | done: 768 sources, 8,007 clips, 3,339 distinct sounds (35 s, 1.4 GB); kinds and what they mean in research/surfaces.md "Voice" | S14 |
| Subtitle rows (S14 part 3, D-037, D-038): `subtitles.py`; ids `VOX:<clip>` (`translation/<lang>/voice.tsv`: 816 clips with words, the sumo games and the ending's untexted lines) and `MOV:<movie>:<nn>` (`movies.tsv`, 72 cues: 28 speech, 44 lyric); the cue timing and kind in `translation/movie-cues.tsv` (from Whisper word timestamps, `boku4 whisper --kind movie --timed`); the Japanese is what Whisper heard, written locally by `boku4 voice --subtitles` (`work/voice/ja.tsv`) and joined in by `Japanese.load`; `tl-init` stubs them, `lint` checks a cue (at most 2 rows of 440 px, no pages), `build` skips them | 888 rows drafted (Opus-TL) and reviewed (Opus-REV, `docs/archive/reviews/s14-r1.tsv`; 15 `{empty}` wordless clips, lyric readings `# UNSURE` until a listen); `build --lang en` unchanged (sha b5838cda...); the overlay that draws them is not built yet | S14 |
| Movie subtitle overlay (S14 part 5, D-037): `build --lang` renders each translated `movies.tsv` cue with our Latin font in the dialogue look (D-008.1; speech white at the bottom, lyrics warm yellow at the top) and packs it into `build/subs/subs.bin` (`subtitles.pack`: 16-level pixels, RLE); `asm/subs.asm` hooks the movie player after each decoded frame (`0x089283E8`) and blends the cues whose span holds the frame's pts into the VRAM frame; nothing re-encoded. EBOOT free space grown to 256 KB | 69 cues, 135 KB. Seen in PPSSPP, a shot every second of all 7 movies (`boku4 movie-sheets`, S14 part 8): every mv01 and mv03 cue drawn in its span (69 of 72 cues land in a shot; the others are under a second long), nothing drawn in the 5 mv02 movies or over the `{empty}` shouts; a `sign` cue kind (D-040.1, white at the top) captions the bus stop sign in mv03's first shot and mv01's last (seen in PPSSPP); lyrics at the top overlap the scrolling credits in mv03, kept as is (D-040.2); the owner watched and listened: lyrics approved (D-040.3) | S14 |
| Voice clip subtitles (S14 part 7, D-038): `build --lang` writes `build/subs/vox.bin` (`subtitles.vox_pack`: one record per `voice.tsv` clip with words, keyed DDDDDD x 100 + NN, its time on screen = max(clip + 0.4 s, 1.2 s + 1 s per 17 characters), the clip's length read from the imported banks' WAVE entries; each distinct line as game cells); `asm/vox.asm` hooks the sound manager's play `0x08907894` (bank name of the played index -> record) and draws the line through the game's own line draw from the text task's frame loop, centred at y 216 in the outlined look, on the sprite pool's top layer (16) so screen fades do not cover it (S14 part 9: on the menus' layer 0xD the drowning fade hid it); `build/eboot.sym` (armips labels, dev) | 808 clips, 503 lines, 35 KB. Seen in PPSSPP: eraser sumo (a call during a bout), the bug-sumo ending's two untexted lines (test ISO `work/s14/probes/end_iso.py I40003`). Seen again on layer 16 (S14 part 9): `005022_00` over the drowning's black screen, the ending's two lines, eraser-sumo calls in a bout. **Not seen:** a bug-sumo bout (same play function as eraser sumo; no bout reached by test ISOs: research/surfaces.md "Voice"), carried to the S17 play-through | S14 |
| `boku4 movie-sheets [--movies ...] [--iso]` (S14 part 8): boots a new game, sets the opening's movie player (`0x089292D0`) to each movie, follows the frame pts and screenshots once a second into `work/movies/<lang>/<movie>/` plus a labelled `sheet.png`; flags shots whose subtitle ink disagrees with the drawn cues (away from cue edges; burned-in credits can trip "extra"). `--watch` only plays (no shots), for watching with sound: the shots make the sound stutter. Needs an empty PPSSPP SAVEDATA (a save makes the title continue instead of a new game) | done: all 7 movies, no flag except 4 mv03 credit frames (checked by eye) | S14 |
| Harness speed-up (S15, owner ruling 2026-12-03): tapped input with RAM polls (`ppsspp.wait_until`, `Debugger.tap`), a new-game state cached per build (`work/states/newgame/<sha256>.ppst`, `smoke --fresh`), state loads detected in RAM (0.1 s instead of a 3 s wait), PPSSPP notices hidden | done; `smoke` 48 s -> 11-22 s; no unthrottle (research/harness.md "Speed") | S15 |
| EBOOT translation data (S15, docs/payload-format.md): the armips code no longer includes anything made from the translation; `tldata.py` writes the EBOOT strings, name slots, beetle names and the subtitle packs after the code record (record format `boku4-eboot-patch/2` with `tl_area`); `asm/subs.asm`, `asm/vox.asm` read their packs through the area's header | done; same EBOOT apart from relocated hooks and the moved data; movie speech and lyric cues and a voice line seen in PPSSPP | S15 |
| Player payload (S15, docs/payload-format.md, format `boku4-payload/1`): `boku4 payload` writes `build/payload/` (manifest, the EBOOT code record, `translation/<lang>/` and `movie-cues.tsv`, our font, our texture PNGs and specs); `boku4 audit payload` hashes 32-byte windows of every payload file against the user's disc, the decrypted EBOOT and the static base, ignoring flat windows | done: 113 files, 1.8 MB; audit clean (the shade epilogue that matched the game is now a `copyorig`) | S15 |
| Patcher (S15): `boku4 patch ISO [--format iso,cso,chd] [--translation DIR-or-edits-file] [--keep]` checks the ISO, makes a temporary workspace (`BOKU4_HOME`, `BOKU4_ASSETS`), runs import, extract, base ELF and the language build from the payload in a child process (`_patch-stage`), then writes ISO, CSO (`cso.py`, our CISO v1 writer) or CHD (`chdman createdvd`, if found) | done: original ISO to English ISO in 13 min; it boots to English dialogue in PPSSPP (`smoke`) | S15 |
| Edits files and the editable reader (S15): `boku4 apply-edits FILE` (`edits.py`, TSV `id old new`, stale rows are conflicts, applied rows go back to `drafted`); `boku4 reader --edit` serves the reader on 127.0.0.1 with an Edit box per row, live preview and that row's lint (`readedit.py`, Host-checked, JSON posts only), save and "Export my changes" (docs/translation-format.md) | done: preview 0.6 s; a save/export/apply round trip tested | S15 |
| Movie credit captions (S15, D-041): `credit` cues in `translation/movie-cues.tsv` and `Credit` rows in `movies.tsv` (role and names, given name first) for every burned-in staff credit in mv01 (27) and mv03 (162); drawn at 80 % on fixed lines up from the bottom, at most 4 at once (`subtitles.credit_slots`, lint), speech lifted above them; the mv03 roll's captions wait for a free line (D-041.4). Credit lines wrap at 550 font px (`subtitles.words`, shared with lint). The movie pack grew to 482 KB, so the EBOOT free space is now 640 KB (`eboot.FREE_SIZE`, research/eboot.md) | drafted (Opus-TL); names checked against the MobyGames credits of the game (2026-12-07): 136 readings confirmed, 26 changed to MobyGames' reading (`# NOTE`), two misreads fixed (Tomoyo Harada, Shawn Layden); 9 readings MobyGames gives only in kanji stay `# UNSURE`. Seen in PPSSPP (`movie-sheets --movies mv01,mv03`): mv01 cards stacked in reading order, the mv03 roll on at most 4 fixed lines under the lyrics; captions can cross the burned-in Japanese names at the bottom corners of mv01, and the line spacing varies by a pixel or two (lines are cropped to their ink) | S15 |
| Patcher window and release (S16): `boku4 gui` (`gui.py`, tkinter: ISO, output, ISO/CSO/CHD, language, custom translation folder or edits file, pspdecrypt path, log); the patcher streams its build stage's output to the log; `boku4 release` writes the payload, audits it, builds `packaging/boku4-patcher.spec` (PyInstaller, onedir: `boku4-patcher.exe` window, `boku4-patch.exe` command line; `frozen_main.py` never shows a traceback dialog) and zips `release/boku4-patch-<ver>-windows.zip` with `payload/`, `README.txt` (docs/README-player.md), the licences and `third_party/` notices, never pspdecrypt (D-042.1). `.github/workflows/release.yml` (macOS beta, Linux) runs only after publishing | done on Windows: the frozen exe and the dev patcher give the same ISO; Linux needs WSL2 (D-003) | S16 |
| Romaji out of translator comments (D-042.2): `lint` warns on two or more lowercase romaji words in a row in a comment (`lint.romaji_problems`); 222 comment lines rewritten as English descriptions | done: 0 warnings | S16 |
| Contributor guide `docs/contributing-translation.md` (import, `reader --edit`, export, patch with an edits file); `movie-sheets` counts credit captions as drawn speech-band ink | done | S16 |
| Pre-publish cleanup (D-044): dead code removed, finished reviews and answered questions archived to docs/archive/, stale research wording fixed, PNG metadata stripped, history packed | done | C1 |

## Build
Requirements: Python 3.12+ and [uv](https://docs.astral.sh/uv/).
```
uv sync                       # create .venv with dev deps
cp local.example.toml local.toml   # then edit the paths
uv run boku4 doctor           # check tools and the ISO
uv run pytest -q
```
One-time git setup in a fresh clone: `git config core.hooksPath .githooks`.

Disc round-trip:
```
uv run boku4 import                     # verify the ISO, unpack into disc/ (re-run = verify)
uv run boku4 build --null               # build/boku4-null.iso, must be byte-identical
uv run boku4 build --recompress         # writer stress test (--level 1 also grows the image)
uv run boku4 emu <original.iso> --out work/ref-title.png
uv run boku4 emu build/boku4-recompress.iso --compare work/ref-title.png   # exit 1 if different
```

EBOOT patching (research/eboot.md):
```
uv run boku4 build --null --eboot       # build/boku4-null-eboot.iso + build/eboot.patch.json
uv run boku4 emu build/boku4-null-eboot.iso --wait 20 --compare work/ref-title.png   # S02 gate
```
`--eboot` decrypts the disc's EBOOT into `work/eboot/`, converts it to a static ELF with free space (`work/eboot/base.elf`), and assembles `asm/main.asm` into `work/eboot/patched.elf`. It then derives the patch record from those two and applies the record to make the EBOOT that goes into the ISO.
`emu` captures the PPSSPP window with Win32 PrintWindow, because the debugger's `gpu.buffer.screenshot` fails while paused on every backend in 1.20.4. The window must be visible (not minimized) and the capture is Windows-only for now. Captures hold game pixels and stay in `work/`.

Font and harness (research/glyphs.md, research/harness.md):
```
uv run boku4 render-font [--ocr]        # labeled glyph sheets in work/font/ (game pixels)
uv run boku4 smoke [iso] [--save-state work/states/first-dialogue.ppst]   # exit 1 if no dialogue
```
`smoke` writes the capture plus the decoded dialogue (`work/smoke.txt`). `--advance N` presses on through N more strings and writes `<out>-1.png/.txt` and so on. Savestates go through PPSSPP's File > Save state menu command because the 1.20.4 WebSocket API has none; loading uses `--state=` or File > Load state (research/harness.md).

Map text (research/event-bytecode.md):
```
uv run boku4 extract --check            # work/text/ja.tsv (game text), then the null round-trip + stress gate
uv run boku4 build --null --text work/text/ja.tsv --out build/t.iso   # must equal the original ISO
uv run boku4 build --null --text my.tsv # replace texts (TSV with id and text columns)
```

### External tools (run as separate programs; never vendored)
| Tool | Version | License | Used for |
|---|---|---|---|
| PPSSPP | 1.20.4 | GPLv2+ | test harness (WebSocket debugger), EBOOT/PRX dumps |
| armips | 0.11.0 | MIT | assembling `asm/` patches |
| pspdecrypt | 1.0 | GPLv3 | EBOOT decryption (dev and patcher) |
| vgmstream-cli | r2168 | ISC-style | decoding SGXD voice (S14) |
| faster-whisper (own env `tools/whisper/`, dev only) | 1.2.1 (CTranslate2 4.9.1, cuBLAS 12.9, cuDNN 9.29; all pinned in `tools/whisper/uv.lock`) | MIT (NVIDIA libraries: NVIDIA license, installed locally from PyPI, never shipped) | transcribing voice and movie audio (S14): `uv run --project tools/whisper python tools/whisper/transcribe.py --models DIR --out OUT.jsonl --list FILES.txt`; Whisper large-v3 weights (MIT, 2.9 GB) download to the `--models` folder outside the repo; output is game speech and stays in `work/` |
| 7-Zip | 26.01 | LGPL | archive handling |
| capstone (Python, dev only) | 5.0 | BSD-3 | disassembling the EBOOT for RE |
| Pillow (Python; the patcher needs it) | 13.0.0 | MIT-CMU (HPND) | contact sheets in `boku4 sweep`; draws the texture overlays and the subtitle packs, so the patcher runs it (S15) |
| numpy (Python; the patcher needs it) | 2.5.5 | BSD-3 | font, texture and subtitle images; the payload audit's fingerprints |
| chdman (MAME tools, optional, from the PATH) | any | GPL-2.0+ / BSD-3 | `boku4 patch --format chd` (`chdman createdvd`) |

A frozen patcher (S16, PyInstaller 6.22, built in a throwaway `uv run --with pyinstaller` environment, never a project dependency) bundles Python (PSF License), numpy, Pillow, Tcl/Tk and the PyInstaller bootloader (GPL with its bundling exception); `boku4 release` copies their licence files into `third_party/`: their notices go into the release next to `LICENSE` (MIT, our code) and `LICENSE-CC-BY-SA-4.0` (our font, translation and drawings), which the payload already carries. pspdecrypt never ships: the player supplies it (D-042.1).

Fonts (committed, `font/overlay/`, from the google/fonts repository): Nunito, Dosis, Knewave, Patrick Hand, all SIL OFL 1.1.

### PPSSPP configuration (portable)
- Portable mode means **no** `installed.txt` next to the exe. With that file present, PPSSPP uses Documents instead. The memstick is `<exe dir>/memstick/`.
- `memstick/PSP/SYSTEM/ppsspp.ini`, section `[General]` (key names checked against v1.20.4 `Core/Config.cpp`):
  - `RemoteDebuggerOnStartup = True`
  - `RemoteISOPort = 45333`: the web server and the WebSocket debugger share this port (`ws://127.0.0.1:45333/debugger`).
  - `DumpFileTypes = 3`: bitmask `DumpFileType` (EBOOT = 1, PRX = 2). It replaced the old `DumpDecryptedEboot` boolean.
  - `CheckForNewVersion = False`
- Side effect: while the web server runs, PPSSPP reports its LAN IP and port to `report.ppsspp.org` about every 9 minutes (`Core/WebServer.cpp`, `RegisterServer`). No setting turns this off.
- `boku4 emu` writes its own `memstick/PSP/SYSTEM/boku4-harness.ini` and starts PPSSPP with `--config=boku4-harness.ini`. PPSSPP resolves that name inside `memstick/PSP/SYSTEM/` and silently ignores an absolute path.

Latin font and VWF (research/renderer.md):
```
uv run boku4 font [--inject]            # build/font/widths.bin (+ fonts with our cells), work/font/latin-preview.png
uv run boku4 build --null --eboot --font --text my.tsv   # asm/vwf.asm reads build/font/widths.bin
```

Translation (docs/translation-format.md, docs/adding-a-language.md):
```
uv run boku4 extract; uv run boku4 script-pack   # the local Japanese index (work/, never committed)
uv run boku4 tl-init --lang en           # stub rows for lines not covered yet
uv run boku4 build --lang en [--fill id]  # build/boku4-en.iso (runs `font --inject` itself)
uv run boku4 lint; uv run boku4 render; uv run boku4 reader   # checks; work/render/en/, work/reader/en.html (local)
uv run boku4 states [iso] [--check]     # work/states/<iso-stem>/dayNN.ppst (one per day; made from, and only valid for, that ISO; --check is the gate)
uv run boku4 textures [--gallery] [--dump PREFIX]   # check the overlays; work/textures/en/gallery.html (local)
uv run boku4 sweep [--iso build/boku4-en.iso] [--days 1-31]   # first dialogue per day state -> work/sweep/sheet.png
```

Text inventory (research/surfaces.md):
```
uv run boku4 script-pack [--stats]      # work/script-ja.txt + work/text/scenes.tsv (game text: never commit)
```
