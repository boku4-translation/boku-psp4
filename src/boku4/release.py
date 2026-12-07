"""`boku4 release` (S16): build the frozen patcher with PyInstaller and package the release zip.

release/boku4-patch-<version>-windows/ (and .zip) holds the onedir build (boku4-patcher = window,
boku4-patch = console), payload/ (a fresh `boku4 payload`, audited), README.txt (docs/README-player.md),
our two licences and third_party/ (licence files of what the frozen build bundles, copied from the
installed packages). Never in it: pspdecrypt (D-042.1), any ISO, anything from disc/ or work/.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from boku4 import config

SPEC = config.REPO / "packaging" / "boku4-patcher.spec"
DIST = config.BUILD / "dist"
PYI_WORK = config.BUILD / "pyi"
OUT = config.REPO / "release"
README = config.REPO / "docs" / "README-player.md"
BUILD_ENV = ["--with", "pyinstaller", "--with", "numpy", "--with", "pillow"]
FORBIDDEN_NAMES = ("pspdecrypt",)
FORBIDDEN_SUFFIXES = (".iso", ".cso", ".chd")
ZIP_DATE = (2000, 1, 1, 0, 0, 0)

# Run inside the build env: where the licence files of the bundled packages are.
_FIND_LICENSES = r"""
import importlib.metadata as m, json, sys
from pathlib import Path
out = {}
for dist in ("numpy", "pillow", "pyinstaller", "pyinstaller-hooks-contrib"):
    d = m.distribution(dist)
    files = {}
    for f in d.files or []:
        if "licen" in f.name.lower() or f.name.lower().startswith(("copying", "notice")):
            if f.parts[0].endswith(".dist-info"):
                rel = "/".join(f.parts[2:] if f.parts[1] == "licenses" else f.parts[1:])
            else:
                continue            # in-package copies duplicate the dist-info ones
            files[rel] = str(d.locate_file(f))
    out[dist] = {"version": d.version, "files": files}
base = Path(sys.base_prefix)
py = {}
if (base / "LICENSE.txt").is_file():
    py["LICENSE.txt"] = str(base / "LICENSE.txt")
tcl = {}
for p in sorted(base.rglob("license.terms")):
    if "demos" not in p.parts:
        tcl[p.parent.name + "-license.terms"] = str(p)
out["_python"] = {"version": sys.version.split()[0], "files": py}
out["_tcltk"] = {"version": "", "files": tcl}
print("LICENSES-JSON " + json.dumps(out))
"""

NOTES = """Third-party notices for the frozen patcher
==========================================

The patcher (boku4-patcher / boku4-patch) is a PyInstaller build. It bundles the components below; their
licence files are in the folders next to this file. Our own code and data are under the licences in the
top folder (LICENSE, LICENSE-CC-BY-SA-4.0).

{listing}
Other things inside the folder `_internal`:
- OpenSSL (libssl, libcrypto; Apache-2.0), zlib, libffi, expat, bzip2 and xz: shipped with Python; see
  python/LICENSE.txt, which lists their notices.
- Microsoft Visual C++ runtime DLLs (VCRUNTIME140, MSVCP140, UCRT): redistributable runtime files.
- NumPy ships OpenBLAS (a libscipy_openblas DLL, BSD-3-Clause); its notice is part of numpy/LICENSE.txt.

PyInstaller itself is GPL-2.0-or-later with a special exception (pyinstaller/COPYING.txt): programs built
with it may be distributed under any licence. Its bootloader (the two .exe files) is covered by that
exception.

NOT included: pspdecrypt (GPLv3). It is a separate program the player gets on their own (see README.txt).
"""


def _uv() -> str:
    exe = shutil.which("uv")
    if not exe:
        raise SystemExit("release: uv not found on the PATH")
    return exe


def build_frozen(log=print) -> None:
    if DIST.exists():
        shutil.rmtree(DIST)
    cmd = [_uv(), "run", *BUILD_ENV, "pyinstaller", str(SPEC), "--distpath", str(DIST), "--workpath", str(PYI_WORK),
           "--noconfirm"]
    log("release: PyInstaller build (about a minute)...")
    r = subprocess.run(cmd, cwd=config.REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit(f"release: PyInstaller failed:\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")


def find_licenses() -> dict:
    r = subprocess.run([_uv(), "run", *BUILD_ENV, "python", "-c", _FIND_LICENSES], cwd=config.REPO,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in r.stdout.splitlines():
        if line.startswith("LICENSES-JSON "):
            return json.loads(line[len("LICENSES-JSON "):])
    raise SystemExit(f"release: could not locate the licence files:\n{r.stderr[-2000:]}")


def _third_party(dest: Path, licenses: dict) -> None:
    labels = {"_python": ("python", "Python (PSF License)"), "_tcltk": ("tcl-tk", "Tcl/Tk (BSD-style, license.terms)"),
              "numpy": ("numpy", "NumPy (BSD-3-Clause, plus bundled components; see its LICENSE.txt)"),
              "pillow": ("pillow", "Pillow (MIT-CMU / HPND)"),
              "pyinstaller": ("pyinstaller", "PyInstaller (GPL-2.0-or-later with bootloader exception)"),
              "pyinstaller-hooks-contrib": ("pyinstaller-hooks-contrib", "pyinstaller-hooks-contrib (Apache-2.0 / GPL hooks)")}
    lines = []
    for key, (folder, title) in labels.items():
        info = licenses.get(key, {})
        files = info.get("files", {})
        if not files:
            print(f"release: WARNING no licence file found for {title}", file=sys.stderr)
            continue
        for rel, src in sorted(files.items()):
            target = dest / folder / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, target)
        ver = f" {info['version']}" if info.get("version") else ""
        lines.append(f"- {title}{ver}: {folder}/ ({len(files)} file(s))")
    (dest / "README.txt").write_text(NOTES.format(listing="\n".join(lines)), encoding="utf-8", newline="\n")


def _check_clean(root: Path) -> None:
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix().lower()
        parts = rel.split("/")
        if (any(n in p.name.lower() for n in FORBIDDEN_NAMES) or p.suffix.lower() in FORBIDDEN_SUFFIXES
                or "disc" in parts[:1] or "work" in parts[:1]):
            raise SystemExit(f"release: forbidden file in the release: {rel}")


def _zip(folder: Path, zpath: Path) -> None:
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    zpath.unlink(missing_ok=True)
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            zi = zipfile.ZipInfo(f"{folder.name}/{p.relative_to(folder).as_posix()}", ZIP_DATE)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = (0o755 if p.suffix in ("", ".exe") else 0o644) << 16
            z.writestr(zi, p.read_bytes(), compresslevel=9)


def platform_name() -> str:
    return {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")


def run(skip_build: bool = False, log=print) -> int:
    from boku4 import payload

    if not skip_build:
        payload.write(payload.OUT, ["en"])
        if payload.run_check(payload.OUT):
            raise SystemExit("release: the payload audit failed")
        build_frozen(log)
    if not (DIST / "boku4-patcher").is_dir():
        raise SystemExit(f"release: {DIST / 'boku4-patcher'} missing (run without --skip-build)")
    manifest = json.loads((payload.OUT / "manifest.json").read_text(encoding="utf-8"))
    name = f"boku4-patch-{manifest['version']}-{platform_name()}"
    folder = OUT / name
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(DIST / "boku4-patcher", folder)
    shutil.copytree(payload.OUT, folder / "payload")
    for lic in ("LICENSE", "LICENSE-CC-BY-SA-4.0"):
        shutil.copyfile(config.REPO / lic, folder / lic)
    if README.is_file():
        shutil.copyfile(README, folder / "README.txt")
    else:
        print(f"release: WARNING {README.relative_to(config.REPO)} missing: no README.txt in the release", file=sys.stderr)
    _third_party(folder / "third_party", find_licenses())
    _check_clean(folder)
    zpath = OUT / f"{name}.zip"
    _zip(folder, zpath)
    log(f"release: {zpath} ({zpath.stat().st_size / 1e6:.1f} MB, {sum(1 for _ in folder.rglob('*') if _.is_file())} files)")
    return 0
