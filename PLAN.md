# PLAN

Task IDs and status. Sprint briefs are private; this table is the public summary. Status values: `todo`, `doing`, `done`, `blocked`, `cut`.

| ID | Milestone | Task | Status |
|---|---|---|---|
| S00 | M0 Setup | Bootstrap: repo, guardrails, `doctor`, tools | done |
| S01 | M1 Tooling | Container round-trip: import, DFI/OFS3/gzip/gzx, ISO rewriter, `build --null` | done |
| S02 | M1 | EBOOT spike: decryption, segments, armips hello, distribution method | done |
| S03 | M1 | Glyph table and PPSSPP harness, `smoke` | done |
| S04 | M1 | Event bytecode, `extract`, reinserter | done |
| S05 | M1 | Text inventory, layout metrics, GO/NO-GO memo | done; GO (D-007) |
| T1 | M1 | Test trim (mutation testing) | folded into T2 (WSL2 deferred, D-003; never ran on its own) |
| S06 | M2 Text | Latin font and VWF | done |
| S07 | M2 | Translation pipeline: TSVs, `build --lang`, `lint`, `reader`, `states` | done |
| S08 | M2 | Story bible, glossary, system text, Latin name-entry keyboard (D-007.3) | done |
| S09 | M2 | Translation draft: the whole game in one session, in parts if needed (D-007.2) | done |
| S10 | M2 | Independent review pass over the whole draft (D-007.2) | done |
| S11 | M2 | Resolve review flags, consistency review, lock wording, owner spot-check (D-007.2) | done; spot-check ruled (D-016), the missed shop and map menu text added, word-order pass; tag m2-text |
| J1 | M2 | Joke and wordplay review of the whole English (D-010) | done; 386 items reviewed, 15 weak jokes fixed and 43 joke names locked (D-017); tag j1-done |
| T2 | M2 | Test trim | done; cosmic-ray per-test kills (tools/mutation_kills.py): 5,593 of 7,856 covered mutants killed, 0 of 42 tests redundant, none deleted |
| S12 | M3 Textures | Texture pipeline, menus, title | done (2026-12-02); unseen screens moved to S17 (D-028.5) |
| S13 | M3 | Diaries, map textures, photos | done (diary, fish dish cards, map backgrounds, cutscene stills, 3D sea signs, PIC0; gallery approved, could tier skipped: D-036) |
| T3 | M3 | Test trim | skipped (owner ruling 2026-12-02) |
| S14 | M4 Voice | Voice and movie subtitles (burned-in credits stay: D-007.4) | done (parts 1-9: decode, Whisper, subtitle rows, movie overlay, voice clip subtitles, per-second movie sheets, owner watch D-040; the bug-sumo bout check is carried to S17) |
| S15 | M5 Patcher | Patcher core, payload audit (starts with the harness speed-up, owner ruling 2026-12-03); also the movie credit captions (D-041) and the payload legal review (D-042) | done |
| S16 | M5 | GUI, packaging, release candidate; romaji quotes out of the translator comments (D-042.2); README on getting pspdecrypt (D-042.1) | done (owner's patcher run D-043; Linux build waits for WSL2, D-003) |
| T4 | M5 | Test trim | skipped (owner ruling 2026-12-02) |
| C1 | M5 | Pre-publish cleanup: inventory, cleanup report, history plan, privacy pass (owner rules on the report) | done; report ruled (D-044), history kept and packed, 28 GB of local outputs pruned |
| S17 | M6 QA | Final QA, legal audit, sign-off. Claude reaches the unseen screens (D-028.5) and a bug-sumo bout with a VOX subtitle (carried from S14) in the emulator, each time-boxed with offline evidence as the fallback; the owner reviews screenshots only, no play-through; also picks the README screenshots. Publishing moves to S18 | done (2026-12-08; owner sign-off D-045, v1.0.0) |
| S18 | M6 Publish | Publish to GitHub: the publishing part of the C1 flip list, landing README with 6-8 screenshots of the English build (allowlisted, never in the payload), private push, then public with the v1.0.0 release; Claude does the work, the owner logs in to gh and gives two yeses | part 1 done (2026-12-09): public at github.com/boku4-translation/boku-psp4, v1.0.0 released (D-046, D-047); left: the macOS CI run, outreach drafts |
