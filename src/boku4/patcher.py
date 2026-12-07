"""`boku4 patch` (S15): the player's patcher. The player's ISO in, a patched ISO, CSO or CHD out.

Steps (docs/payload-format.md "What the patcher does"):
1. Verify the ISO (UCJS-10095 v1.02) and the payload's manifest hashes.
2. Make a temporary workspace: assets/ (the payload's translation, font and textures; `--translation DIR`
   replaces translation/<lang>/ with the folder's TSVs, `--translation FILE` applies an edits file over
   them) and home/ (disc/, work/, build/ and a local.toml naming pspdecrypt).
3. Run the build stage in a child process with BOKU4_HOME and BOKU4_ASSETS pointing there (boku4.config
   reads them at import): unpack the ISO, index its text (extract, script-pack), then the same language
   build as `boku4 build --lang`, with the payload's EBOOT code record instead of armips.
4. Write the ISO, or compress it to CSO (boku4.cso) or CHD (chdman, only if it is installed).
Nothing of the game is kept: the workspace is deleted at the end (`--keep` keeps it for debugging).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from boku4 import config

FORMATS = ("iso", "cso", "chd")


def default_payload() -> Path:
    """Next to the frozen patcher (release), else build/payload (dev)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "payload"
    return config.BUILD / "payload"


def pspdecrypt_name() -> str:
    return "pspdecrypt.exe" if os.name == "nt" else "pspdecrypt"


def try_find_pspdecrypt(given: Path | None = None) -> Path | None:
    """find_pspdecrypt without raising: None when it is nowhere (the GUI asks the player)."""
    try:
        return find_pspdecrypt(given)
    except SystemExit:
        return None


def find_pspdecrypt(given: Path | None) -> Path:
    """The player's own pspdecrypt (D-042.1: we never ship it): --pspdecrypt, a copy they put next to the
    payload folder, or local.toml (dev)."""
    if given:
        return given
    exe = pspdecrypt_name()
    beside = default_payload().parent / exe
    if beside.is_file():
        return beside
    try:
        return config.path("tools", "pspdecrypt")
    except config.ConfigError:
        raise SystemExit("patch: pspdecrypt not found. It is not included: get it yourself (see the README), "
                         f"then put {exe} next to the patcher or pass --pspdecrypt PATH") from None


def default_output(iso: Path, lang: str, fmt: str) -> Path:
    """<iso name>-<lang>.<fmt> next to the ISO (the extension follows the format)."""
    return iso.with_name(f"{iso.stem}-{lang}.{fmt}")


def _self_cmd() -> list[str]:
    return [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "boku4"]


def _stream(cmd: list[str], env: dict | None, log) -> int:
    """Run a child process, sending each line of its stdout+stderr to `log` (UTF-8). No console window flashes
    when the parent is a windowed exe."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    p = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         text=True, encoding="utf-8", errors="replace", creationflags=flags)
    assert p.stdout is not None
    for line in p.stdout:
        line = line.rstrip()
        if line:
            log(line)
    return p.wait()


def _assets(payload: Path, dest: Path, lang: str, translation: Path | None, log) -> None:
    for top in ("translation", "font", "textures"):
        if (payload / top).is_dir():
            shutil.copytree(payload / top, dest / top)
    if translation is None:
        return
    tdir = dest / "translation" / lang
    if translation.is_dir():
        tsvs = sorted(translation.glob("*.tsv"))
        if not tsvs:
            raise SystemExit(f"patch: {translation} holds no .tsv files")
        for p in tdir.glob("*.tsv"):
            p.unlink()
        for p in tsvs:
            shutil.copyfile(p, tdir / p.name)
        log(f"patch: translation from {translation} ({len(tsvs)} files)")
    else:
        from boku4 import edits

        report = edits.apply(edits.read(translation), tdir)
        log(f"patch: edits from {translation.name}: {report.applied} applied, {len(report.conflicts)} conflicts")
        for c in report.conflicts:
            log(f"  conflict: {c}")
        if report.conflicts:
            raise SystemExit("patch: the edits file does not match this translation (see the conflicts)")


def run(iso: Path, out: Path, lang: str = "en", translation: Path | None = None, fmt: str = "iso",
        payload: Path | None = None, pspdecrypt: Path | None = None, keep: bool = False, log=print) -> int:
    from boku4 import build, importer

    t0 = time.monotonic()
    if fmt not in FORMATS:
        raise SystemExit(f"patch: --format is one of {', '.join(FORMATS)}")
    if fmt == "chd" and not shutil.which("chdman"):
        raise SystemExit("patch: CHD needs chdman (from MAME tools) on the PATH; use --format iso or cso")
    payload = payload or default_payload()
    if not iso.is_file():
        raise SystemExit(f"patch: ISO not found: {iso}")
    if translation is not None and not translation.exists():
        raise SystemExit(f"patch: custom translation not found: {translation}")
    if not (payload / "manifest.json").is_file():
        raise SystemExit(f"patch: payload folder not found or incomplete: {payload} "
                         "(the 'payload' folder must sit next to the patcher)")
    if pspdecrypt is not None and not pspdecrypt.is_file():
        raise SystemExit(f"patch: pspdecrypt not found: {pspdecrypt}")
    manifest = json.loads((payload / "manifest.json").read_text(encoding="utf-8"))
    for rel, digest in manifest["files"].items():
        if not (payload / rel).is_file() or build.sha256_file(payload / rel) != digest:
            raise SystemExit(f"patch: payload file {rel} is missing or damaged")
    if lang not in manifest["langs"] and translation is None:
        raise SystemExit(f"patch: the payload has no '{lang}' translation ({', '.join(manifest['langs'])})")
    log(f"patch: checking {iso.name}...")
    if build.sha256_file(iso) != manifest["iso_sha256"]:
        raise SystemExit(f"patch: {iso.name} is not UCJS-10095 v1.02 (Boku no Natsuyasumi 4); "
                         "the patch only fits that exact ISO")
    tool = find_pspdecrypt(pspdecrypt)
    work = Path(tempfile.mkdtemp(prefix="boku4-patch-"))
    try:
        (work / "home").mkdir()
        (work / "assets").mkdir()
        _assets(payload, work / "assets", lang, translation, log)
        (work / "home" / "local.toml").write_text(
            f"[disc]\niso = {json.dumps(str(iso.resolve()))}\n[tools]\npspdecrypt = {json.dumps(str(tool.resolve()))}\n",
            encoding="utf-8")
        built = work / "home" / "build" / f"boku4-{lang}.iso"
        env = {**os.environ, "BOKU4_HOME": str(work / "home"), "BOKU4_ASSETS": str(work / "assets"),
               "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
        rc = _stream(_self_cmd() + ["_patch-stage", str(iso.resolve()), str(built), lang,
                                    str((payload / "eboot.patch.json").resolve())], env, log)
        if rc != 0:
            log("patch: the build stage failed")
            return 1
        out.parent.mkdir(parents=True, exist_ok=True)
        if fmt == "iso":
            shutil.move(built, out)
        elif fmt == "cso":
            from boku4 import cso

            cso.write(built, out, log=log)
        else:
            if _stream(["chdman", "createdvd", "-f", "-i", str(built), "-o", str(out)], None, log) != 0:
                log("patch: chdman failed")
                return 1
        log(f"patch: wrote {out} ({time.monotonic() - t0:.0f}s)")
        return 0
    finally:
        if keep:
            log(f"patch: workspace kept at {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)


def stage(iso: Path, out: Path, lang: str, record_path: Path, log=print) -> int:
    """The build stage, run inside the workspace (BOKU4_HOME / BOKU4_ASSETS set before boku4 imports)."""
    from boku4 import build, eboot, extract, importer, scriptpack

    if importer.run(iso, config.DISC, verify_iso=False, log=log, fingerprints=False):
        return 1
    # the static base ELF (work/eboot/base.elf): the EBOOT text rows are read from it (ebtext)
    wdir = config.WORK / "eboot"
    wdir.mkdir(parents=True, exist_ok=True)
    enc = (config.DISC / "iso" / eboot.EBOOT_PATH).read_bytes()
    (wdir / "base.elf").write_bytes(eboot.make_base(eboot.decrypt(enc, config.path("tools", "pspdecrypt"), wdir))[0])
    extract.write_tsv(config.WORK / "text" / "ja.tsv", log=log)
    scriptpack.write(config.WORK / "script-ja.txt", config.WORK / "text" / "scenes.tsv", log=log)
    record = json.loads(record_path.read_text(encoding="utf-8"))
    build.build_lang(iso, out, lang, record=record, log=log)
    return 0
