# Testing learnings

Written by the test-trim sessions (T1–T4). Each entry says what made some tests redundant, so later sessions don't write them again. Read this before adding tests (see `.claude/rules/tests.md`).

## Entry template
### Tn — YYYY-MM-DD — module
- **Tool:** mutmut / cosmic-ray, mutants killed X of Y
- **Deleted:** N tests. Why they were redundant:
- **Pattern to avoid:**
- **Pattern that earned its keep:**

## Entries
### T2 — 2026-11-29 — the 20 modules the tests import (T1 folded in: it never ran)
- **Tool:** cosmic-ray (WSL2 deferred, D-003) through `tools/mutation_kills.py`, which records *which* tests kill each mutant (cosmic-ray alone stops at the first failure). 17,626 mutants: 9,770 on lines no test runs; of the 7,856 covered, 5,593 killed (incl. 34 timeouts, 26 import errors), 2,263 survived.
- **Deleted:** 0 of 42 tests. Every test but one kills mutants that no other test kills, and no test's kills fall inside another's. The one with 0 kills (`test_counts_only_added_test_functions_for_the_over_three_warning`) tests a regex constant, which cosmic-ray does not mutate; two hand mutations of the regex fail it, so it stays.
- **Pattern to avoid:** none found yet; the "at most about 2 new tests per change" rule has kept the suite free of duplicates. Near misses to watch: `test_pim2_4bpp_unswizzles_blocks_and_puts_low_nibble_left` (211 kills, 1 unique: the latin inject round-trip covers the same unswizzle) and `test_override_in_an_earlier_file_does_not_take_the_shared_group` (17 kills, 2 unique). Don't add another test whose path goes through the same unswizzle or group-override code.
- **Pattern that earned its keep:** round-trip and gate tests on synthetic data carry most kills: `test_latin_inject_roundtrips_swizzle_and_touches_only_our_cells` 1,157, `test_static_conversion_applies_psp_relocations_like_the_loader` 666, `test_splice_moves_later_texts_and_events_...` 393, the key-row and map-menu patch tests about 390-410 each.
- **Where the suite is thin (not fixed here; trims prune, they don't add):** most survivors are in latinfont (706), lint (234), prx (210), translation (187), containers (133). Almost all mutants are uncovered in the tool-driving modules (ppsspp, sweep, states, audit's disc match), which by design are checked by `smoke`, `sweep` and the pre-commit hook, not by unit tests.
- **Tool traps (Windows, Python 3.14):** coverage's default `sys.monitoring` core records a line only once, so `--cov-context=test` keeps one test per line and every kill looks unique: set `COVERAGE_CORE=ctrace`. cosmic-ray's `test-command` runs a bare `python` (not the project venv), and every job then fails to start and is counted as "not surviving": always check `cr-report` against a `baseline`, and look at outcomes, not just the survivor count.
