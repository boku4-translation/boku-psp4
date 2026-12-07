"""`boku4 smoke`: boot an ISO, play a scripted input path to the first dialogue,
detect it from RAM and capture it. Research: research/harness.md.

Path (new game): circle through title, new game and name entry; START skips the
opening movie; the first field scene opens with a dialogue. The harness taps circle every
few frames (START every sixth tap) and polls RAM, so the path takes about 13 s instead of 45 s.
Detection: the message object pointed to by MSG_OBJ holds a pointer to the
string being shown at +MSG_STR; while a dialogue is up it points into the map's
event data and the first u16 there is a glyph index.
New-game cache: the first run on a build saves a state at the first dialogue,
work/states/newgame/<sha256 of the ISO>.ppst, and later runs on that same build load it
(`--fresh` plays the path again). A state holds the build's code and text in RAM, so the
key is the ISO's hash and a state is never used for another build.
Captures hold game pixels and stay in work/.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from boku4 import config, ppsspp

MSG_OBJ = 0x08ADC584   # static global (EBOOT bss, vaddr) -> message object
MSG_STR = 0x20         # field: pointer to the current string (u16 glyph indices)
MSG_REVEAL = 0x3C      # field: 0 or 3 once the page has typed out (research/renderer.md "Typewriter")
RAM_LO, RAM_HI = 0x08800000, 0x0A000000
MAX_GLYPH = 0x7FF      # any cell of the two font pages (our Latin cells reach 0x7FF)
NEWGAME = config.WORK / "states" / "newgame"
TYPE_OUT = 2.0         # the longest wait for a page to type out


def current_string(dbg: ppsspp.Debugger) -> int | None:
    """Address of the dialogue string being shown, or None."""
    obj = dbg.read_u32(MSG_OBJ)
    if not RAM_LO <= obj < RAM_HI:
        return None
    ptr = dbg.read_u32(obj + MSG_STR)
    if not RAM_LO <= ptr < RAM_HI:
        return None
    first = int.from_bytes(dbg.read(ptr, 2), "little")
    return ptr if first <= MAX_GLYPH else None


def typed_out(dbg: ppsspp.Debugger) -> bool:
    obj = dbg.read_u32(MSG_OBJ)
    return RAM_LO <= obj < RAM_HI and dbg.read(obj + MSG_REVEAL, 1)[0] in (0, 3)


def wait_typed(dbg: ppsspp.Debugger, timeout: float = TYPE_OUT) -> None:
    """Let the page finish typing out: poll the reveal state, at most `timeout` seconds."""
    time.sleep(0.2)            # the reveal state lags the new string by a few frames
    ppsspp.wait_until(lambda: typed_out(dbg), timeout, 0.05)


def iso_sha256(iso: Path) -> str:
    """The ISO's SHA-256, remembered per path, size and mtime in NEWGAME/hashes.json."""
    iso = Path(iso).resolve()
    st = iso.stat()
    idx_path = NEWGAME / "hashes.json"
    idx = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.is_file() else {}
    key = f"{iso}|{st.st_size}|{st.st_mtime_ns}"
    if key not in idx:
        h = hashlib.sha256()
        with open(iso, "rb") as f:
            while chunk := f.read(1 << 22):
                h.update(chunk)
        idx = {k: v for k, v in idx.items() if not k.startswith(f"{iso}|")}
        idx[key] = h.hexdigest()
        NEWGAME.mkdir(parents=True, exist_ok=True)
        idx_path.write_text(json.dumps(idx, indent=1), encoding="utf-8")
    return idx[key]


def newgame_state(iso: Path) -> Path:
    """The cached first-dialogue state of this exact build (it may not exist yet)."""
    return NEWGAME / f"{iso_sha256(iso)}.ppst"


def launch_at_dialogue(iso: Path, fresh: bool = False, timeout: float = 150.0, log=print,
                       verbose: bool = False, **launch_args):
    """Launch PPSSPP and get to the new game's first dialogue: from the build's cached state, or by
    playing the path (and then caching the state). Returns (proc, dbg, string address or None)."""
    exe = config.ppsspp()
    cached = newgame_state(iso)
    if cached.is_file() and not fresh:
        proc, dbg = ppsspp.launch(exe, iso.resolve(), config.debugger_port(), state=cached, **launch_args)
        found = ppsspp.wait_until(lambda: current_string(dbg), 10.0)
        if found is not None:
            return proc, dbg, found
        log(f"smoke: cached state {cached.name} shows no dialogue; playing the path")
        ppsspp.quit_(proc, dbg)
    proc, dbg = ppsspp.launch(exe, iso.resolve(), config.debugger_port(), **launch_args)
    found = to_first_dialogue(dbg, timeout, verbose)
    if found is not None and (fresh or not cached.is_file()):
        dbg.pause()
        try:
            ppsspp.save_state(exe, proc, cached)
        finally:
            dbg.resume()
    return proc, dbg, found


def run(iso: Path, out: Path, timeout: float = 150.0, log: bool = False,
        save_state: Path | None = None, advance: int = 0, fresh: bool = False) -> int:
    """`advance`: after the first dialogue, press on through that many more strings,
    capturing and decoding each into <out stem>-1.png/.txt, -2, ..."""
    exe = config.ppsspp()
    t0 = time.monotonic()
    proc, dbg, found = launch_at_dialogue(iso, fresh, timeout, verbose=log)
    try:
        if found is None:
            print(f"smoke: no dialogue within {timeout:.0f}s")
            return 1
        wait_typed(dbg)
        cap = ppsspp.capture_window(proc.pid)
        text = _decode(dbg, found)
        if save_state is not None:
            ppsspp.save_state(exe, proc, save_state)
            print(f"smoke: savestate {save_state}")
        extra = []
        ptr = found
        for n in range(1, advance + 1):
            ptr = _next_string(dbg, ptr)
            if ptr is None:
                print(f"smoke: no string #{n} after pressing on")
                break
            extra.append((n, ptr, ppsspp.capture_window(proc.pid), _decode(dbg, ptr)))
    finally:
        ppsspp.quit_(proc, dbg)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(cap.png())
    out.with_suffix(".thumb").write_bytes(cap.thumbnail())
    if text:
        out.with_suffix(".txt").write_text(text + "\n", encoding="utf-8")
    print(f"smoke: first dialogue at {time.monotonic() - t0:.0f}s, string at 0x{found:08X}; wrote {out}")
    for n, ptr, c, t in extra:
        o = out.with_name(f"{out.stem}-{n}{out.suffix}")
        o.write_bytes(c.png())
        o.with_suffix(".txt").write_text(t + "\n", encoding="utf-8")
        print(f"smoke: string #{n} at 0x{ptr:08X}; wrote {o}")
    return 0 if len(extra) == advance else 1


def to_first_dialogue(dbg: ppsspp.Debugger, timeout: float = 150.0, log: bool = False) -> int | None:
    """Play the new-game path until the first dialogue string is up; its address or None.
    Taps circle every few frames and START every sixth tap (START skips the opening movie and
    does nothing harmful in the menus)."""
    taps = 0
    t0 = time.monotonic()

    def mash() -> None:
        nonlocal taps
        taps += 1
        dbg.tap("start" if taps % 6 == 0 else "circle")
        if log and taps % 20 == 0:
            print(f"smoke: t={time.monotonic() - t0:5.1f}s obj={dbg.read_u32(MSG_OBJ):08X}")

    return ppsspp.wait_until(lambda: current_string(dbg), timeout, 0.15, mash)


def _next_string(dbg: ppsspp.Debugger, prev: int, timeout: float = 30.0) -> int | None:
    """Press circle until the message object shows a different string; let it type out."""
    def changed() -> int | None:
        ptr = current_string(dbg)
        return ptr if ptr is not None and ptr != prev else None

    ptr = ppsspp.wait_until(changed, timeout, 0.25, lambda: dbg.tap("circle", 6))
    if ptr is not None:
        wait_typed(dbg)
    return ptr


def _decode(dbg: ppsspp.Debugger, ptr: int) -> str:
    """The string decoded with glyphs.tsv (written next to the capture, in work/)."""
    from boku4 import font, textscan

    raw = dbg.read(ptr, 512)
    vals = [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]
    table = {i: c for i, (c, _) in font.load_table().items()} if font.TABLE.is_file() else {}
    return textscan.decode(vals, table)
