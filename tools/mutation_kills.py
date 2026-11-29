"""Per-test mutation kills for the test-trim sessions (T2-T4; docs/testing-learnings.md).

cosmic-ray (run through `uv run --with cosmic-ray`) makes the mutant list; this script applies each
mutant in its own copy of the repo and runs only the tests that cover the mutated lines (pytest-cov
contexts), without -x, so it records *which* tests kill each mutant. A test that kills nothing, or
only mutants another test also kills, is a trim candidate. Windows-native (no WSL needed).

    uv run --with cosmic-ray --with pytest-cov python tools/mutation_kills.py OUT_DIR [--jobs 16] [modules...]

OUT_DIR gets cov.json (line -> tests), mutants.jsonl (one line per mutant: module, operator,
occurrence, lines, tests run, failed tests, outcome) and summary.txt. Nothing in the repo changes:
mutants are written only into OUT_DIR/w*/ copies.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import shutil
import subprocess
import sys
import tarfile
import io
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PY = REPO / ".venv" / "Scripts" / "python.exe"
if not PY.exists():
    PY = REPO / ".venv" / "bin" / "python"
DEFAULT = ["audit", "dfi", "containers", "eboot", "prx", "events", "textcodec", "scriptpack", "font",
           "latinfont", "config", "vwf", "states", "sweep", "ppsspp", "ebtext", "systext", "translation",
           "lint", "reader"]


def make_copy(dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    blob = subprocess.run(["git", "archive", "HEAD"], cwd=REPO, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(blob)) as t:
        t.extractall(dst, filter="data")
    # the working tree may be ahead of HEAD: overlay src/ and tests/ as they are now
    for d in ("src", "tests"):
        shutil.copytree(REPO / d, dst / d, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    if (REPO / "local.toml").exists():
        shutil.copy2(REPO / "local.toml", dst / "local.toml")
    if (REPO / "disc").exists() and not (dst / "disc").exists():
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(dst / "disc"), str(REPO / "disc")],
                           capture_output=True, check=True)
        else:
            (dst / "disc").symlink_to(REPO / "disc")


def env_for(copy: Path) -> dict:
    e = dict(os.environ)
    e["PYTHONPATH"] = str(copy / "src")
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    return e


def coverage(out: Path, copy: Path) -> dict[str, dict[int, list[str]]]:
    """file (src/boku4/x.py) -> line -> test node ids that execute it."""
    data = copy / ".coverage"
    # the sys.monitoring core (default on 3.14) records a line once, so per-test contexts are lost
    env = dict(env_for(copy), COVERAGE_CORE="ctrace")
    subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--cov=boku4",
                    "--cov-context=test", f"--cov-report=", "tests"], cwd=copy, env=env,
                   check=True, capture_output=True)
    import coverage as cov
    cd = cov.CoverageData(basename=str(data))
    cd.read()
    res: dict[str, dict[int, list[str]]] = {}
    for f in cd.measured_files():
        rel = Path(f).resolve().relative_to(copy.resolve()).as_posix()
        by = cd.contexts_by_lineno(f)
        res[rel] = {ln: sorted({c.split("|")[0] for c in ctx if c}) for ln, ctx in by.items()}
    (out / "cov.json").write_text(json.dumps(res), encoding="utf-8")
    return res


def mutants(out: Path, mods: list[str]) -> list[dict]:
    """The mutant list from `cosmic-ray init` (one session per module)."""
    import sqlite3
    res = []
    for m in mods:
        cfg = out / f"cr_{m}.toml"
        db = out / f"cr_{m}.sqlite"
        cfg.write_text(f'[cosmic-ray]\nmodule-path = "src/boku4/{m}.py"\ntimeout = 60.0\n'
                       'excluded-modules = []\ntest-command = "none"\n\n[cosmic-ray.distributor]\nname = "local"\n',
                       encoding="utf-8")
        if db.exists():
            db.unlink()
        subprocess.run([shutil.which("cosmic-ray") or "cosmic-ray", "init", str(cfg), str(db)], cwd=REPO,
                       check=True, capture_output=True)
        c = sqlite3.connect(db)
        for mp, op, args, occ, r0, r1 in c.execute(
                "select module_path, operator_name, operator_args, occurrence, start_pos_row, end_pos_row "
                "from mutation_specs"):
            res.append({"module": Path(mp).as_posix(), "op": op, "args": json.loads(args) if args else {},
                        "occ": occ, "lines": [r0, r1]})
        c.close()
    return res


def run_one(copy: Path, mu: dict, tests: list[str], originals: dict[str, str]) -> dict:
    from cosmic_ray.mutating import mutate_code
    from cosmic_ray.plugins import get_operator
    args = mu["args"] if isinstance(mu["args"], dict) else json.loads(mu["args"] or "{}")
    op = get_operator(mu["op"])(**args)
    src = originals[mu["module"]]
    new = mutate_code(src, op, mu["occ"])
    rec = dict(mu, tests=tests)
    if new is None or new == src:
        return dict(rec, outcome="no-op", failed=[])
    target = copy / mu["module"]
    target.write_text(new, encoding="utf-8", newline="")
    try:
        p = subprocess.run([str(PY), "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no", "-rfE",
                            *tests], cwd=copy, env=env_for(copy), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=30)
        failed = sorted({ln.split(" ", 2)[1].split(" - ")[0] for ln in p.stdout.splitlines()
                         if ln.startswith(("FAILED ", "ERROR "))})
        if p.returncode == 0:
            outcome = "survived"
        elif p.returncode in (2, 3, 4) or not failed:   # collection or import error: not one test's kill
            outcome, failed = "error-all", []
        else:
            outcome = "killed"
        return dict(rec, outcome=outcome, failed=failed)
    except subprocess.TimeoutExpired:
        return dict(rec, outcome="timeout", failed=[])
    finally:
        target.write_text(src, encoding="utf-8", newline="")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("modules", nargs="*")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 4))
    a = ap.parse_args()
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    mods = a.modules or DEFAULT
    base = out / "w0"
    make_copy(base)
    cov = coverage(out, base)
    all_tests = sorted({t for f in cov.values() for ts in f.values() for t in ts})
    mus = mutants(out, mods)
    todo, rows = [], []
    for mu in mus:
        lines = cov.get(mu["module"], {})
        ts = sorted({t for ln in range(mu["lines"][0], mu["lines"][1] + 1) for t in lines.get(ln, [])})
        if ts:
            todo.append((mu, ts))
        else:
            rows.append(dict(mu, tests=[], outcome="uncovered", failed=[]))
    print(f"{len(mus)} mutants, {len(todo)} covered, {len(all_tests)} tests; {a.jobs} workers", flush=True)
    copies = [base] + [out / f"w{i}" for i in range(1, a.jobs)]
    for c in copies[1:]:
        make_copy(c)
    originals = {m: (base / m).read_text(encoding="utf-8") for m in {mu["module"] for mu, _ in todo}}
    chunks = [todo[i::a.jobs] for i in range(a.jobs)]

    def worker(i: int) -> list[dict]:
        return [run_one(copies[i], mu, ts, originals) for mu, ts in chunks[i]]

    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for part in ex.map(worker, range(a.jobs)):
            rows.extend(part)
    with (out / "mutants.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    summarize(out, rows, all_tests)


def summarize(out: Path, rows: list[dict], all_tests: list[str]) -> None:
    oc = Counter(r["outcome"] for r in rows)
    kills: dict[str, set[int]] = defaultdict(set)
    for i, r in enumerate(rows):
        for t in r["failed"]:
            kills[t].add(i)
    killed = oc["killed"] + oc["timeout"] + oc["error-all"]
    lines = [f"outcomes: {dict(oc)}",
             f"score (killed incl. timeout/error-all, over covered non-no-op): "
             f"{killed}/{killed + oc['survived']}", "", "per test: kills, unique kills, subset-of"]
    for t in all_tests:
        k = kills.get(t, set())
        others = set().union(*(v for u, v in kills.items() if u != t)) if kills else set()
        uniq = k - others
        sup = [u for u, v in kills.items() if u != t and k and k <= v]
        lines.append(f"{t}\t{len(k)}\t{len(uniq)}\t{', '.join(sup[:3])}")
    (out / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:3]))


if __name__ == "__main__":
    main()
