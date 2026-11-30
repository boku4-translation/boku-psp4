"""`boku4 audit --staged`: the pre-commit legal and size gate.

Rejects (exit 1):
  - CJK text in any staged text file not listed in audit-cjk-allow.txt
  - binary files not listed in audit-allow.txt
  - files over 1 MB
  - runs of >= 64 bytes that match the local disc (needs `boku4 import`; warns and skips without it)
Warns:
  - a staged diff that adds more than 3 `def test_` functions
"""

from __future__ import annotations

import fnmatch
import re
import hashlib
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


def load_disc_exempt(path: Path) -> set[tuple[str, str]]:
    """audit-disc-allow.txt: {(repo path, SHA-256)} of files the disc-match check skips (D-019)."""
    if not path.is_file():
        return set()
    out = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            digest, name = line.split()
            out.add((name, digest))
    return out


def disc_exempt(path: str, data: bytes, exempt: set[tuple[str, str]]) -> bool:
    """Only the exact listed bytes at the listed path: any change is checked again."""
    return (path, hashlib.sha256(data).hexdigest()) in exempt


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


# ---------------------------------------------------------------- disc match
# The index holds a 64-bit fingerprint of every 32-byte block of disc data,
# aligned to the start of each file (raw and every decompressed layer).
# Any shared run of >= 63 bytes fully contains one such aligned block, so
# checking every 32-byte window of a staged file catches every 64-byte run.
# Constant or 8-byte-periodic blocks (padding, fills) are left out.

_K = (0x9E3779B97F4A7C15, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9, 0x27D4EB2F165667C5)


def _mix(w0, w1, w2, w3):
    import numpy as np

    k = [np.uint64(x) for x in _K]
    fps = w0 * k[0] + w1 * k[1] + w2 * k[2] + w3 * k[3]  # wraps mod 2**64
    boring = (w0 == w1) & (w1 == w2) & (w2 == w3)
    return fps, boring


def block_fingerprints(data: bytes):
    import numpy as np

    n = len(data) // 32
    w = np.frombuffer(data, dtype="<u8", count=n * 4).reshape(n, 4)
    fps, boring = _mix(w[:, 0], w[:, 1], w[:, 2], w[:, 3])
    return fps[~boring]


def window_fingerprints(data: bytes):
    """(fingerprints, start offsets) of every 32-byte window of `data`."""
    import numpy as np

    out_f, out_o = [], []
    for phase in range(8):
        m = (len(data) - phase) // 8
        if m < 4:
            continue
        w = np.frombuffer(data, dtype="<u8", count=m, offset=phase)
        fps, boring = _mix(w[:-3], w[1:-2], w[2:-1], w[3:])
        offs = phase + 8 * np.arange(len(fps))
        out_f.append(fps[~boring])
        out_o.append(offs[~boring])
    if not out_f:
        return np.zeros(0, np.uint64), np.zeros(0, np.int64)
    return np.concatenate(out_f), np.concatenate(out_o)


class Fingerprinter:
    def __init__(self):
        self.parts = []

    def add(self, data: bytes) -> None:
        import numpy as np

        if len(data) >= 32:
            self.parts.append(np.unique(block_fingerprints(data)))

    def save(self, path: Path) -> int:
        import numpy as np

        allfp = np.unique(np.concatenate(self.parts)) if self.parts else np.zeros(0, np.uint64)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.save(path, allfp)
        return len(allfp)


def load_fingerprints(path: Path):
    import numpy as np

    return np.load(path, mmap_mode="r")


def first_disc_match(data: bytes, index) -> int | None:
    import numpy as np

    if len(data) < 32 or len(index) == 0:
        return None
    fps, offs = window_fingerprints(data)
    pos = np.searchsorted(index, fps)
    pos[pos >= len(index)] = len(index) - 1
    hits = np.asarray(index)[pos] == fps
    return int(offs[hits].min()) if hits.any() else None


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def audit_staged(repo: Path) -> list[Finding]:
    bin_allow = load_patterns(repo / "audit-allow.txt")
    cjk_allow = load_patterns(repo / "audit-cjk-allow.txt")
    exempt = load_disc_exempt(repo / "audit-disc-allow.txt")
    names = _git(repo, "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR").split(b"\x00")
    fp_path = repo / "disc" / "fingerprints.npy"
    index = load_fingerprints(fp_path) if fp_path.is_file() else None
    if index is None:
        findings = [Finding("disc/", "WARN",
                            f"disc/ not imported (`boku4 import`): {DISC_RUN}-byte disc-match check skipped")]
    else:
        findings = []
    for raw in filter(None, names):
        path = raw.decode("utf-8")
        data = _git(repo, "show", f":{path}")
        findings.extend(check_blob(path, data, bin_allow, cjk_allow))
        if index is not None and not disc_exempt(path, data, exempt):
            hit = first_disc_match(data, index)
            if hit is not None:
                findings.append(Finding(path, "REJECT",
                                        f"bytes at offset {hit} match original disc data (legal rule)"))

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
