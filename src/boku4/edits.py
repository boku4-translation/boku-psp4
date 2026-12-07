"""Edits files (S15, "Editable reader for retranslation"): a small, shareable list of changed English.

Format: UTF-8 TSV with the header `id<TAB>old<TAB>new`, one row per changed text: the row id, the
English it had when it was edited, and the new English (translation notation, no tabs or newlines).
Written by the editable reader's "Export my changes" (`reader --edit`), merged by `boku4 apply-edits`
and by the patcher's `--translation FILE`. Applying an edit replaces only that row's text line in its
translation file and resets its status to `drafted`. An edit whose id is unknown, or whose `old` no
longer matches the file (someone changed the row since), is a conflict and is not applied.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

HEADER = "id\told\tnew"
SKIP = ("status", "locked", "joke-names")


@dataclass(frozen=True)
class Edit:
    id: str
    old: str
    new: str


@dataclass
class Report:
    applied: int = 0
    already: int = 0
    conflicts: list[str] = field(default_factory=list)


def read(path: Path) -> list[Edit]:
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if not lines or lines[0] != HEADER:
        raise ValueError(f"{path.name}: not an edits file (first line must be {HEADER!r})")
    out = []
    for n, line in enumerate(lines[1:], start=2):
        if not line.strip():
            continue
        f = line.split("\t")
        if len(f) != 3:
            raise ValueError(f"{path.name}:{n}: expected 3 tab-separated fields")
        out.append(Edit(*f))
    return out


def write(path: Path, edits: list[Edit]) -> None:
    for e in edits:
        if any(c in s for s in (e.id, e.old, e.new) for c in "\t\r\n"):
            raise ValueError(f"{e.id}: tabs and line breaks cannot go in an edits file")
    path.write_text(HEADER + "\n" + "".join(f"{e.id}\t{e.old}\t{e.new}\n" for e in edits),
                    encoding="utf-8", newline="\n")


def apply(edits: list[Edit], tdir: Path) -> Report:
    """Merge `edits` into the translation folder `tdir` (one language's TSVs)."""
    from boku4 import translation

    rep = Report()
    where: dict[str, tuple[Path, int, translation.Row]] = {}
    for p in sorted(tdir.glob("*.tsv")):
        if p.stem not in SKIP:
            for r in translation.parse(p):
                where[r.id] = (p, r.line, r)
    changed: dict[Path, list[str]] = {}
    done: list[str] = []
    for e in edits:
        if any(c in e.new for c in "\t\r\n"):
            rep.conflicts.append(f"{e.id}: the new text has a tab or a line break")
            continue
        if e.id not in where:
            rep.conflicts.append(f"{e.id}: no such row")
            continue
        p, line, row = where[e.id]
        if row.text == e.new:
            rep.already += 1
            continue
        if row.text != e.old:
            rep.conflicts.append(f"{e.id}: the row changed since the edit (now {row.text!r})")
            continue
        lines = changed.setdefault(p, p.read_text(encoding="utf-8").split("\n"))
        lines[line - 1] = f"{row.id}\t{row.speaker}\t{e.new}"
        rep.applied += 1
        done.append(e.id)
    for p, lines in changed.items():
        p.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    status = tdir / "status.tsv"
    if done and status.is_file():
        keep = set(done)
        rows = status.read_text(encoding="utf-8").split("\n")
        for k, ln in enumerate(rows):
            f = ln.split("\t")
            if len(f) >= 2 and f[0] in keep:
                rows[k] = "\t".join([f[0], "drafted", *f[2:]])
        status.write_text("\n".join(rows), encoding="utf-8", newline="\n")
    return rep
