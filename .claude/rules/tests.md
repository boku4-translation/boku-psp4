---
paths: ["tests/**"]
---

# Test rules

1. **Every test names the bug or behavior it would catch**, in its name or a one-line `# Catches:` comment. If you can't name one, don't write the test. "Covers function X" doesn't count.
2. **Extend an existing test file by default.** Make a new file only for a new module with no home.
3. **A normal change adds at most about 2 new tests.** Bug fixes are the exception: the repro test is the one that matters, so always add it.
4. **Read `docs/testing-learnings.md` first.** It records what made earlier tests redundant (filled in by the T1–T4 trims).
5. Prefer one test that checks a real round-trip or gate over many tests of internals. Byte-identical round-trips and PPSSPP screenshots are the project's main safety net.
6. Tests never need the disc to pass on a clean clone. Tests that need `disc/` or PPSSPP skip with a clear reason when it is missing.
7. No Japanese literals in test files, because the audit rejects CJK. Build test strings from code points: `"".join(map(chr, [0x3053, ...]))`. Don't type `\u` escapes through Claude's editing tools: they may write the real character.

The pre-commit audit warns when a diff adds more than 3 `def test_` functions.
