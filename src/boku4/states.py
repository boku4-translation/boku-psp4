"""`boku4 states`: warp savestates, one per day (research/harness.md, "Warp states").

1. Base: play the new-game path through the opening (pressing circle) until the player has free
   control in Boku's room on day 1; save work/states/<iso-stem>/base-free.ppst.
2. Per day N: reload the base, write the day (game state +0x1C), 07:00 and the morning period flag,
   then walk out of the room so the next map loads under day N; save dayNN.ppst and a capture
   next to it.
3. `--check`: reload every day state and require the day to read back and the picture to be live
   (not black). This is the S07 gate.
A savestate holds the game's RAM, so it only works on the ISO it was made from (a state from the
null ISO crashed or showed Japanese on the English build). Each set therefore lives in its own
folder, work/states/<iso-stem>/, with manifest.json: ISO path, size, mtime and sha256.
`require_matching` (used by `--check` and `boku4 sweep`) refuses a set made from another ISO.
Savestates and captures hold game memory and pixels: work/ only.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import time
from pathlib import Path

from boku4 import config, ppsspp, smoke

GAME_STATE = 0x08AC5BDC     # -> game state: +0x1C day (1-31), +0x1D hour, +0x1E minute
DAY, HOUR, MINUTE = 0x1C, 0x1D, 0x1E
PERIOD = 0x08AC272D         # 1 morning (set by the next-day routine 0x0892D6B0), 2 night
DAYS = range(1, 32)
STATES = config.WORK / "states"
MANIFEST = "manifest.json"
# from the base position (Boku's room, beside the bed) out through the sliding door
WALK_OUT = [((0.0, 1.0), 2.5), ((-1.0, 0.35), 2.5)]   # left with a little up: slides along the wall into the door
MAP_CHANGED = 20.0          # thumbnail distance (mean luma) that means another map is on screen


class StaleStates(Exception):
    """The state set was made from another ISO (or has no manifest)."""


def set_dir(iso: Path) -> Path:
    """Folder of the state set for `iso`: work/states/<iso-stem>/."""
    return STATES / Path(iso).stem


def base_path(iso: Path) -> Path:
    return set_dir(iso) / "base-free.ppst"


def day_path(day: int, iso: Path) -> Path:
    return set_dir(iso) / f"day{day:02d}.ppst"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 22):
            h.update(chunk)
    return h.hexdigest()


def write_manifest(iso: Path) -> dict:
    """Record the ISO the set in set_dir(iso) is made from."""
    iso = Path(iso)
    st = iso.stat()
    m = {"iso": str(iso.resolve()), "size": st.st_size, "mtime_ns": st.st_mtime_ns, "sha256": _sha256(iso)}
    set_dir(iso).mkdir(parents=True, exist_ok=True)
    (set_dir(iso) / MANIFEST).write_text(json.dumps(m, indent=2), encoding="utf-8")
    return m


def stale_reason(iso: Path) -> str | None:
    """Why the state set for `iso` does not match it, or None when it does. The hash is only
    recomputed when the mtime differs from the manifest's."""
    iso = Path(iso)
    mf = set_dir(iso) / MANIFEST
    if not mf.is_file():
        return f"{mf} is missing (states made before manifests existed, or never made)"
    if not iso.is_file():
        return f"{iso} does not exist"
    try:
        m = json.loads(mf.read_text(encoding="utf-8"))
        want_size, want_mtime, want_sha = m["size"], m["mtime_ns"], m["sha256"]
    except (ValueError, KeyError, TypeError):
        return f"{mf} is unreadable"
    st = iso.stat()
    if st.st_size != want_size:
        return f"ISO size is {st.st_size}, the states were made from {want_size} bytes"
    if st.st_mtime_ns != want_mtime and _sha256(iso) != want_sha:
        return "ISO content changed since the states were made"
    return None


def require_matching(iso: Path) -> Path:
    """The state-set folder for `iso`, or StaleStates with the rebuild command."""
    why = stale_reason(iso)
    if why:
        raise StaleStates(f"states for {Path(iso).name} are stale: {why}\n"
                          f"  rebuild: uv run boku4 states {iso} --base")
    return set_dir(iso)


def _slot(exe: Path) -> Path:
    return exe.parent / "memstick" / "PSP" / "PPSSPP_STATE"


LOAD_MARK = 0x08800000      # user RAM below the EBOOT (0x08804000): zero in every state, never touched
MARK = 0xB0C4B0C4


def load_state(exe: Path, proc, dbg: ppsspp.Debugger, src: Path, settle: float = 0.3) -> None:
    """Load `src` in the running emulator: copy it into slot 0 and use File > Load state. Done when
    a marker written to LOAD_MARK is gone (the state's RAM replaced it: about 0.1 s), then `settle`
    seconds for a frame to draw."""
    import ctypes

    slot = next(iter(sorted(_slot(exe).glob("*_0.ppst"))), None) or _slot(exe) / "UCJS10095_1.02_0.ppst"
    shutil.copyfile(src, slot)
    hwnd = ppsspp._main_window(proc.pid)
    cmd = ppsspp.menu_command(hwnd, "load state")
    if cmd is None:
        raise ppsspp.DebuggerError("no File > Load state menu item")
    dbg.write_u32(LOAD_MARK, MARK)
    user32 = ctypes.WinDLL("user32")
    user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    user32.PostMessageW(hwnd, 0x111, cmd, 0)
    if not ppsspp.wait_until(lambda: dbg.read_u32(LOAD_MARK) != MARK, 15.0, 0.05):
        raise ppsspp.DebuggerError(f"the state {src.name} did not load")
    time.sleep(settle)


def _gs(dbg: ppsspp.Debugger) -> int:
    return dbg.read_u32(GAME_STATE)


def live(cap: ppsspp.Capture) -> bool:
    """The picture is not (nearly) black."""
    th = cap.thumbnail()
    return sum(th) / max(len(th), 1) > 12


def make_base(iso: Path, log=print, timeout: float = 420.0) -> int:
    """Play through the opening to free control and save BASE. Starts from the build's cached
    first-dialogue state (`smoke.launch_at_dialogue`). The opening ends about 109 s after the first
    dialogue when circle is tapped every 0.2 s, and its longest gap without text is about 11 s
    (S15), so 15 s without text after at least 90 s means free control in Boku's room."""
    exe = config.ppsspp()
    proc, dbg, first = smoke.launch_at_dialogue(iso, log=log)
    try:
        if first is None:
            log("states: no first dialogue")
            return 1
        t0 = last_text = time.monotonic()
        while time.monotonic() - t0 < timeout:
            if smoke.current_string(dbg) is not None:
                last_text = time.monotonic()
            elif time.monotonic() - t0 > 90 and time.monotonic() - last_text > 15:
                break           # the opening is over
            dbg.tap("circle")
            time.sleep(0.2)
        else:
            log("states: the opening did not end")
            return 1
        base_path(iso).parent.mkdir(parents=True, exist_ok=True)
        for old in base_path(iso).parent.glob("day*.*"):
            old.unlink()            # day states warped from an older base are stale too
        ppsspp.save_state(exe, proc, base_path(iso))
        write_manifest(iso)
        log(f"states: base {base_path(iso)} (day {dbg.read(_gs(dbg) + DAY, 1)[0]}, "
            f"after {time.monotonic() - t0:.0f}s)")
        return 0
    finally:
        ppsspp.quit_(proc, dbg)


def warp(dbg: ppsspp.Debugger, proc, day: int) -> bool:
    """Write the day and morning, then walk (up / left pulses) until another map is on screen."""
    gs = _gs(dbg)
    dbg.write(gs + DAY, bytes([day, 7, 0]))
    dbg.write(PERIOD, bytes([1]))
    start = ppsspp.capture_window(proc.pid).thumbnail()
    (ux, uy), up_secs = WALK_OUT[0]
    dbg.analog(ux, uy)                   # up along the bed to the doorway
    time.sleep(up_secs)
    (lx, ly), left_secs = WALK_OUT[1]
    dbg.analog(lx, ly)                   # then keep pushing into the door until the map changes:
    end = time.monotonic() + left_secs + 6.0   # turning back (up again) walks him away from it
    moved = False
    while time.monotonic() < end:
        time.sleep(0.3)
        dbg.press("circle", 4)           # the sliding door opens on circle
        if ppsspp.thumb_distance(start, ppsspp.capture_window(proc.pid).thumbnail()) > MAP_CHANGED:
            moved = True
            break
    dbg.analog(0, 0)
    if moved:
        time.sleep(5)           # fade out, load, fade in
    return moved


def make_days(iso: Path, days, log=print) -> int:
    exe = config.ppsspp()
    BASE = base_path(iso)
    proc, dbg = ppsspp.launch(exe, iso.resolve(), config.debugger_port(), state=BASE)
    bad = 0
    try:
        for d in days:
            load_state(exe, proc, dbg, BASE)
            moved = warp(dbg, proc, d)
            got = dbg.read(_gs(dbg) + DAY, 1)[0]
            cap = ppsspp.capture_window(proc.pid)
            ok = moved and got == d and live(cap)
            bad += not ok
            ppsspp.save_state(exe, proc, day_path(d, iso))
            day_path(d, iso).with_suffix(".png").write_bytes(cap.png())
            why = "no map change" if not moved else f"day reads {got}" if got != d else "black picture"
            log(f"states: day {d:2d} -> {day_path(d, iso).name} ({'ok' if ok else 'FAIL: ' + why})")
    finally:
        ppsspp.quit_(proc, dbg)
    return 1 if bad else 0


def check(iso: Path, days, log=print) -> int:
    """Gate: every day state loads, keeps its day and shows a live picture."""
    exe = config.ppsspp()
    try:
        require_matching(iso)
    except StaleStates as e:
        log(f"states: {e}")
        return 1
    missing = [d for d in days if not day_path(d, iso).is_file()]
    if missing:
        log(f"states: missing {', '.join(day_path(d, iso).name for d in missing)} (run `boku4 states {iso}`)")
        return 1
    proc, dbg = ppsspp.launch(exe, iso.resolve(), config.debugger_port(), state=day_path(days[0], iso))
    bad = 0
    try:
        for d in days:
            load_state(exe, proc, dbg, day_path(d, iso))
            got = dbg.read(_gs(dbg) + DAY, 1)[0]
            ok = got == d and live(ppsspp.capture_window(proc.pid))
            bad += not ok
            if not ok:
                log(f"  FAIL day {d}: day reads {got}")
    finally:
        ppsspp.quit_(proc, dbg)
    log(f"states check: {len(days) - bad}/{len(days)} day states load")
    return 1 if bad else 0


def run(iso: Path | None, base: bool, do_check: bool, days: list[int] | None) -> int:
    iso = iso or config.BUILD / "boku4-null.iso"
    days = days or list(DAYS)
    if do_check:
        return check(iso, days)
    stale = None if base else stale_reason(iso)
    if stale and base_path(iso).is_file():
        print(f"states: {stale}; remaking the base")
    if base or stale or not base_path(iso).is_file():
        if make_base(iso):
            return 1
    return make_days(iso, days)


SCREENSHOT_KEY = {"Screenshot": "1-140"}   # F10 (PPSSPP keycode; F12 toggles the debugger), for `play`


def play(iso: Path | None, day: int, log=print) -> int:
    """`boku4 play DAY`: open PPSSPP on the day's warp state for a person to play (owner spot-checks).
    Blocks until PPSSPP is closed, then copies the F10 screenshots taken meanwhile to work/play/."""
    import subprocess

    iso = iso or config.BUILD / "boku4-en.iso"
    if day not in DAYS:
        log(f"play: day {day} is not 1-31")
        return 2
    try:
        require_matching(iso)
    except StaleStates as e:
        log(f"play: {e}")
        return 1
    src = day_path(day, iso)
    if not src.is_file():
        log(f"play: no state for day {day} (run `uv run boku4 states {iso}`)")
        return 1
    exe = config.ppsspp()
    system = exe.parent / "memstick" / "PSP" / "SYSTEM"
    ppsspp.write_harness_ini(system / ppsspp.HARNESS_INI, config.debugger_port(),
                             general={"ScreenshotsAsPNG": "True"})
    ppsspp.ensure_state_keys(system / "controls.ini", SCREENSHOT_KEY)
    shots = exe.parent / "memstick" / "PSP" / "SCREENSHOT"
    before = set(shots.rglob("*.png")) if shots.is_dir() else set()
    log(f"play: day {day} on {iso.name}; close the PPSSPP window when you're done")
    subprocess.run([str(exe), f"--config={ppsspp.HARNESS_INI}", f"--state={src.resolve()}", str(iso.resolve())])
    new = sorted(set(shots.rglob("*.png")) - before) if shots.is_dir() else []
    if new:
        out = config.WORK / "play"
        out.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%H%M%S")
        for k, f in enumerate(new, 1):
            shutil.copy2(f, out / f"day{day:02d}-{stamp}-{k}.png")
        log(f"play: {len(new)} screenshot(s) -> {out}")
    return 0


NEXT_MAP = 0x088390B4       # in 0x08839024 (room change): the next map's name, NUL-terminated, is at sp


def warp_to(iso: Path | None, name: str, day: int = 1, var: list[str] | None = None, log=print,
            night: bool = False, out: str | None = None) -> int:
    """`boku4 warp MAP`: walk out of the base state's room, with the next map's name replaced; saves
    work/states/<iso-stem>/MAP.ppst (or OUT.ppst) and a capture. `var` pokes script variables ("E8=1", hex)
    first; `night` sets the period flag to 2 (night) instead of 1 (morning)."""
    iso = iso or config.BUILD / "boku4-en.iso"
    try:
        require_matching(iso)
    except StaleStates as e:
        log(f"warp: {e}")
        return 1
    if not (config.DISC / "cdimg" / "map_gz" / f"M_{name}.bin.gz").is_file():
        log(f"warp: no map {name}")
        return 2
    exe = config.ppsspp()
    proc, dbg = ppsspp.launch(exe, iso.resolve(), config.debugger_port(), state=base_path(iso))
    try:
        load_state(exe, proc, dbg, base_path(iso))
        gs = _gs(dbg)
        dbg.write(gs + DAY, bytes([day, 7, 0]))
        dbg.write(PERIOD, bytes([2 if night else 1]))
        for v in var or []:
            n, val = (int(x, 16) for x in v.split("="))
            dbg.write(gs + 0x9978 + n, bytes([val]))
        dbg.call("cpu.breakpoint.add", address=NEXT_MAP, enabled=True)
        for (x, y), secs in WALK_OUT[:1]:
            dbg.analog(x, y)
            time.sleep(secs)
        dbg.analog(*WALK_OUT[1][0])
        hit, end = False, time.monotonic() + 30
        while not hit and time.monotonic() < end:
            time.sleep(0.2)
            if dbg.call("cpu.status").get("stepping"):
                gpr = next(c for c in dbg.call("cpu.getAllRegs")["categories"] if c["name"] == "GPR")
                sp = dict(zip(gpr["registerNames"], gpr["uintValues"]))["sp"]
                dbg.call("cpu.breakpoint.remove", address=NEXT_MAP)
                dbg.write(sp, name.encode() + bytes(8 - len(name)))
                dbg.send("cpu.resume")
                hit = True
            else:                   # not press(): it waits for frames, and none pass at the breakpoint
                dbg.send("input.buttons.press", button="circle", duration=4)
        dbg.analog(0, 0)
        if not hit:
            log("warp: the room change did not happen")
            return 1
        time.sleep(7)               # fade out, load, fade in
        cap, dest = ppsspp.capture_window(proc.pid), set_dir(iso) / f"{out or name}.ppst"
        dest.with_suffix(".png").write_bytes(cap.png())
        ppsspp.save_state(exe, proc, dest)
        log(f"warp: {name} on day {day} -> {dest}" + ("" if live(cap) else " (black picture)"))
        return 0 if live(cap) else 1
    finally:
        ppsspp.quit_(proc, dbg)
