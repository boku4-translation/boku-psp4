"""`boku4 doctor`: check the local environment before any sprint work.

Result levels: OK, WARN (works, but not as pinned), PENDING (waits on a later
sprint or an owner action; says which), FAIL (blocks work; exit code 1).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LOCAL_TOML = REPO / "local.toml"
EXAMPLE_TOML = REPO / "local.example.toml"
HASH_CACHE = REPO / "work" / ".iso-hash.json"

PYTHON_MIN = (3, 12)
PPSSPP_PIN = "1.20.4"  # exact version the harness is written against
PPSSPP_MIN = (1, 19)
ISO_SHA256 = "cc44ed954d4e297760ab4890a249d0fde0e8207e145f7e330dce74aecb2b444a"  # UCJS-10095 v1.02


@dataclass
class Check:
    name: str
    level: str  # OK | WARN | PENDING | FAIL
    detail: str


def _run(cmd: list[str], timeout: float = 20) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return -1, str(e)
    out = (p.stdout or b"") + (p.stderr or b"")
    if out.count(b"\x00") > len(out) // 4:  # wsl.exe speaks UTF-16LE
        text = out.decode("utf-16-le", "replace")
    else:
        text = out.decode("utf-8", "replace")
    return p.returncode, text


def _first_match(pattern: str, text: str) -> str | None:
    m = re.search(pattern, text)
    return m.group(1) if m else None


def _win_file_version(path: Path) -> str | None:
    """Read the FileVersion resource of a Windows exe (no third-party deps)."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    ver = ctypes.windll.version
    size = ver.GetFileVersionInfoSizeW(str(path), None)
    if not size:
        return None
    buf = ctypes.create_string_buffer(size)
    if not ver.GetFileVersionInfoW(str(path), 0, size, buf):
        return None
    ptr = ctypes.c_void_p()
    n = wintypes.UINT()
    if not ver.VerQueryValueW(buf, "\\", ctypes.byref(ptr), ctypes.byref(n)):
        return None
    ffi = ctypes.cast(ptr, ctypes.POINTER(wintypes.DWORD * 13)).contents
    ms, ls = ffi[2], ffi[3]
    return f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}"


def _resolve(p: str) -> Path:
    path = Path(os.path.expandvars(os.path.expanduser(p)))
    return path if path.is_absolute() else (REPO / path).resolve()


def _sha256_cached(iso: Path) -> str:
    st = iso.stat()
    key = {"path": str(iso), "size": st.st_size, "mtime_ns": st.st_mtime_ns}
    try:
        cached = json.loads(HASH_CACHE.read_text())
        if {k: cached.get(k) for k in key} == key:
            return cached["sha256"]
    except (OSError, ValueError, KeyError):
        pass
    h = hashlib.sha256()
    with iso.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    digest = h.hexdigest()
    HASH_CACHE.parent.mkdir(parents=True, exist_ok=True)
    HASH_CACHE.write_text(json.dumps({**key, "sha256": digest}))
    return digest


def _tool(cfg: dict, key: str, label: str, version_cmd: list[str] | None,
          version_re: str | None, pending: str | None = None) -> Check:
    raw = cfg.get("tools", {}).get(key)
    if not raw:
        if pending:
            return Check(label, "PENDING", pending)
        return Check(label, "FAIL", f"tools.{key} missing in local.toml")
    path = _resolve(raw)
    if not path.is_file():
        return Check(label, "FAIL", f"not found: {path}")
    if version_cmd is None:
        return Check(label, "OK", f"{path.name} (no version flag)")
    _, out = _run([str(path), *version_cmd])
    v = _first_match(version_re, out) if version_re else None
    return Check(label, "OK" if v else "WARN", f"{v or 'version unknown'} ({path.name})")


def gather() -> list[Check]:
    checks: list[Check] = []

    py = sys.version_info
    checks.append(Check("python", "OK" if py >= PYTHON_MIN else "FAIL",
                        f"{py.major}.{py.minor}.{py.micro}"))

    uv = shutil.which("uv")
    if uv:
        _, out = _run([uv, "--version"])
        checks.append(Check("uv", "OK", _first_match(r"uv (\S+)", out) or out.strip()))
    else:
        checks.append(Check("uv", "FAIL", "uv not on PATH"))

    if not LOCAL_TOML.is_file():
        checks.append(Check("local.toml", "FAIL",
                            f"missing; copy {EXAMPLE_TOML.name} to local.toml and edit paths"))
        return checks
    try:
        cfg = tomllib.loads(LOCAL_TOML.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        checks.append(Check("local.toml", "FAIL", f"parse error: {e}"))
        return checks
    checks.append(Check("local.toml", "OK", str(LOCAL_TOML.name)))

    # PPSSPP: version pinned here, debugger settings checked in its ini.
    raw = cfg.get("tools", {}).get("ppsspp")
    if not raw or not _resolve(raw).is_file():
        checks.append(Check("ppsspp", "FAIL", f"not found: {raw}"))
    else:
        exe = _resolve(raw)
        v = _win_file_version(exe)
        if v is None:
            checks.append(Check("ppsspp", "WARN", f"version unreadable ({exe.name})"))
        else:
            vt = tuple(int(x) for x in v.split(".")[:2])
            lvl = "FAIL" if vt < PPSSPP_MIN else ("OK" if v == PPSSPP_PIN else "WARN")
            checks.append(Check("ppsspp", lvl, f"{v} (pin {PPSSPP_PIN})"))
        checks.append(_ppsspp_ini(exe, cfg))

    checks.append(_tool(cfg, "armips", "armips", [], r"armips assembler v(\S+)"))
    checks.append(_tool(cfg, "sevenzip", "7z", ["i"], r"7-Zip (?:\[\d+\] )?(\S+)"))
    checks.append(_tool(cfg, "pspdecrypt", "pspdecrypt", None, None))
    checks.append(_tool(cfg, "vgmstream", "vgmstream", [], r"vgmstream CLI decoder (\S+)"))
    checks.extend(_wsl_mutmut())

    iso_raw = cfg.get("disc", {}).get("iso")
    if not iso_raw:
        checks.append(Check("iso", "FAIL", "disc.iso missing in local.toml"))
    else:
        iso = _resolve(iso_raw)
        if not iso.is_file():
            checks.append(Check("iso", "FAIL", f"not found: {iso}"))
        else:
            digest = _sha256_cached(iso)
            ok = digest == ISO_SHA256
            checks.append(Check("iso sha256", "OK" if ok else "FAIL",
                                digest[:16] + ("... matches UCJS-10095 v1.02" if ok else "... unknown dump")))

    disc = REPO / "disc"
    checks.append(Check("disc/ import", "OK" if disc.is_dir() else "PENDING",
                        "present" if disc.is_dir() else "created by `boku4 import` (S01)"))
    return checks


def _ppsspp_ini(exe: Path, cfg: dict) -> Check:
    # Portable mode = no installed.txt next to the exe; memstick is ./memstick.
    if (exe.parent / "installed.txt").exists():
        return Check("ppsspp ini", "FAIL", "installed.txt present: PPSSPP would use Documents, not ./memstick")
    ini = exe.parent / "memstick" / "PSP" / "SYSTEM" / "ppsspp.ini"
    if not ini.is_file():
        return Check("ppsspp ini", "FAIL", f"missing {ini}")
    text = ini.read_text(encoding="utf-8", errors="replace")
    want_port = str(cfg.get("ppsspp", {}).get("debugger_port", 45333))
    need = {
        "RemoteDebuggerOnStartup": "True",
        "RemoteISOPort": want_port,
    }
    bad = [k for k, v in need.items()
           if not re.search(rf"^{k}\s*=\s*{re.escape(v)}\s*$", text, re.M | re.I)]
    m = re.search(r"^DumpFileTypes\s*=\s*(\d+)", text, re.M)
    if not m or not int(m.group(1)) & 1:  # DumpFileType::EBOOT = 1 << 0
        bad.append("DumpFileTypes&1")
    if bad:
        return Check("ppsspp ini", "FAIL", "wrong/missing: " + ", ".join(bad))
    return Check("ppsspp ini", "OK", f"debugger on port {want_port}, EBOOT/PRX dump on")


def _wsl_mutmut() -> list[Check]:
    wsl = shutil.which("wsl")
    note = "owner deferred the WSL2 install (admin); needed by T1 test-trim"
    if not wsl:
        return [Check("wsl2", "PENDING", note), Check("mutmut", "PENDING", "needs WSL2")]
    rc, out = _run([wsl, "--status"])
    if rc != 0 or "not installed" in out.lower():
        return [Check("wsl2", "PENDING", note), Check("mutmut", "PENDING", "needs WSL2")]
    checks = [Check("wsl2", "OK", "installed")]
    rc, out = _run([wsl, "-e", "sh", "-lc", "mutmut --version"], timeout=60)
    if rc == 0:
        checks.append(Check("mutmut", "OK", out.strip().splitlines()[-1]))
    else:
        checks.append(Check("mutmut", "PENDING", "not installed in WSL (`pipx install mutmut`), needed by T1"))
    return checks


def run(verbose: bool = False) -> int:
    checks = gather()
    width = max(len(c.name) for c in checks)
    for c in checks:
        print(f"  {c.level:<7} {c.name:<{width}}  {c.detail}")
    fails = sum(c.level == "FAIL" for c in checks)
    pend = sum(c.level == "PENDING" for c in checks)
    print(f"doctor: {'FAIL' if fails else 'pass'} ({fails} fail, {pend} pending)")
    return 1 if fails else 0
