"""`boku4 audit --staged`: the pre-commit legal and size gate.

Rejects (exit 1):
  - CJK text in any staged text file not listed in audit-cjk-allow.txt
  - binary files not listed in audit-allow.txt
  - files over 1 MB
  - runs of >= 64 bytes that match the local disc (S01; skipped with a warning until disc/ exists)
Warns:
  - a staged diff that adds more than 3 `def test_` functions
"""

from __future__ import annotations

import fnmatch
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

MAX_BYTES = 1024 * 1024
MAX_NEW_TESTS = 3
DISC_RUN = 64

# Hiragana, Katakana, CJK symbols/punct, CJK ext A, unified ideographs,
# compatibility ideographs, halfwidth katakana.
CJK_RANGES = [
    (0x3000, 0x303F), (0x3040, 0x309F), (0x30A0, 0x30FF), (0x31F0, 0x31FF),
    (0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF), (0xFF66, 0xFF9F),
]
# Built from code points so this source stays ASCII and passes its own audit.
CJK_RE = re.compile("[" + "".join(f"{chr(a)}-{chr(b)}" for a, b in CJK_RANGES) + "]")
TEST_DEF_RE = re.compile(r"^\+\s*(?:async\s+)?def\s+test_", re.M)


@dataclass
class Finding:
    path: str
    level: str  # REJECT | WARN
    msg: str


def load_patterns(path: Path) -> list[str]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line)
    return out


def _matches(path: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(path, p) for p in patterns)


def is_binary(data: bytes) -> bool:
    if b"\x00" in data[:8192]:
        return True
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return False


def check_blob(path: str, data: bytes, bin_allow: list[str], cjk_allow: list[str]) -> list[Finding]:
    found: list[Finding] = []
    if len(data) > MAX_BYTES:
        found.append(Finding(path, "REJECT", f"{len(data)} bytes > 1 MB limit"))
    if is_binary(data):
        if not _matches(path, bin_allow):
            found.append(Finding(path, "REJECT", "binary file not in audit-allow.txt"))
        return found
    text = data.decode("utf-8")
    if not _matches(path, cjk_allow):
        for lineno, line in enumerate(text.splitlines(), 1):
            m = CJK_RE.search(line)
            if m:
                found.append(Finding(path, "REJECT",
                                     f"line {lineno}: CJK character U+{ord(m.group()):04X} (no Japanese in the repo)"))
                break
    return found


def count_added_tests(diff: str) -> int:
    return len(TEST_DEF_RE.findall(diff))


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def audit_staged(repo: Path) -> list[Finding]:
    bin_allow = load_patterns(repo / "audit-allow.txt")
    cjk_allow = load_patterns(repo / "audit-cjk-allow.txt")
    names = _git(repo, "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR").split(b"\x00")
    findings: list[Finding] = []
    for raw in filter(None, names):
        path = raw.decode("utf-8")
        data = _git(repo, "show", f":{path}")
        findings.extend(check_blob(path, data, bin_allow, cjk_allow))

    if not (repo / "disc").is_dir():
        findings.append(Finding("disc/", "WARN",
                                f"disc/ not imported yet: {DISC_RUN}-byte disc-match check skipped (S01)"))
    # TODO(S01): index disc/ and reject staged blobs sharing a >= 64-byte run with it.

    diff = _git(repo, "diff", "--cached", "-U0", "--", "*.py").decode("utf-8", "replace")
    n = count_added_tests(diff)
    if n > MAX_NEW_TESTS:
        findings.append(Finding("tests", "WARN",
                                f"diff adds {n} test functions (> {MAX_NEW_TESTS}); see .claude/rules/tests.md"))
    return findings


def run_staged(repo: Path | None = None) -> int:
    if repo is None:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        if top.returncode != 0:
            print("audit: not inside a git repo", file=sys.stderr)
            return 2
        repo = Path(top.stdout.strip())
    findings = audit_staged(repo)
    for f in findings:
        print(f"audit {f.level}: {f.path}: {f.msg}", file=sys.stderr)
    rejects = sum(f.level == "REJECT" for f in findings)
    if rejects:
        print(f"audit: {rejects} rejection(s); commit blocked", file=sys.stderr)
        return 1
    return 0
