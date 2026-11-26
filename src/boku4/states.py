"""`boku4 states`: warp savestates, one per day (research/harness.md, "Warp states").

1. Base: play the new-game path through the opening (pressing circle) until the player has free
   control in Boku's room on day 1; save work/states/base-free.ppst.
2. Per day N: reload the base, write the day (game state +0x1C), 07:00 and the morning period flag,
   then walk out of the room so the next map loads under day N; save work/states/dayNN.ppst and a
   capture next to it.
3. `--check`: reload every day state and require the day to read back and the picture to be live
   (not black). This is the S07 gate.
Savestates and captures hold game memory and pixels: work/ only.
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from boku4 import config, ppsspp, smoke

GAME_STATE = 0x08AC5BDC     # -> game state: +0x1C day (1-31), +0x1D hour, +0x1E minute
DAY, HOUR, MINUTE = 0x1C, 0x1D, 0x1E
PERIOD = 0x08AC272D         # 1 morning (set by the next-day routine 0x0892D6B0), 2 night
DAYS = range(1, 32)
STATES = config.WORK / "states"
BASE = STATES / "base-free.ppst"
# from the base position (Boku's room, beside the bed) out through the sliding door
WALK_OUT = [((0.0, 1.0), 2.5), ((-1.0, 0.35), 2.5)]   # left with a little up: slides along the wall into the door
MAP_CHANGED = 20.0          # thumbnail distance (mean luma) that means another map is on screen


def day_path(day: int) -> Path:
    return STATES / f"day{day:02d}.ppst"


def _slot(exe: Path) -> Path:
    return exe.parent / "memstick" / "PSP" / "PPSSPP_STATE"


def load_state(exe: Path, proc, dbg: ppsspp.Debugger, src: Path, settle: float = 3.0) -> None:
    """Load `src` in the running emulator: copy it into slot 0 and use File > Load state."""
    import ctypes

    slot = next(iter(sorted(_slot(exe).glob("*_0.ppst"))), None) or _slot(exe) / "UCJS10095_1.02_0.ppst"
    shutil.copyfile(src, slot)
    hwnd = ppsspp._main_window(proc.pid)
    cmd = ppsspp.menu_command(hwnd, "load state")
    if cmd is None:
        raise ppsspp.DebuggerError("no File > Load state menu item")
    user32 = ctypes.WinDLL("user32")
    user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    user32.PostMessageW(hwnd, 0x111, cmd, 0)
    time.sleep(settle)


def _gs(dbg: ppsspp.Debugger) -> int:
    return dbg.read_u32(GAME_STATE)


def live(cap: ppsspp.Capture) -> bool:
    """The picture is not (nearly) black."""
    th = cap.thumbnail()
    return sum(th) / max(len(th), 1) > 12


def make_base(iso: Path, log=print, timeout: float = 420.0) -> int:
    """Play through the opening to free control and save BASE."""
    exe = config.ppsspp()
    proc, dbg = ppsspp.launch(exe, iso.resolve(), config.debugger_port())
    try:
        if smoke.to_first_dialogue(dbg, 150) is None:
            log("states: no first dialogue")
            return 1
        t0 = last_text = time.monotonic()
        while time.monotonic() - t0 < timeout:
            if smoke.current_string(dbg) is not None:
                last_text = time.monotonic()
            elif time.monotonic() - t0 > 100 and time.monotonic() - last_text > 30:
                break           # the opening is over: no text for 30 s
            dbg.press("circle", 4)
            time.sleep(0.7)
        else:
            log("states: the opening did not end")
            return 1
        time.sleep(3)
        ppsspp.save_state(exe, proc, BASE)
        log(f"states: base {BASE} (day {dbg.read(_gs(dbg) + DAY, 1)[0]}, "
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
    proc, dbg = ppsspp.launch(exe, iso.resolve(), config.debugger_port(), state=BASE)
    bad = 0
    try:
        time.sleep(3)
        for d in days:
            load_state(exe, proc, dbg, BASE)
            moved = warp(dbg, proc, d)
            got = dbg.read(_gs(dbg) + DAY, 1)[0]
            cap = ppsspp.capture_window(proc.pid)
            ok = moved and got == d and live(cap)
            bad += not ok
            ppsspp.save_state(exe, proc, day_path(d))
            day_path(d).with_suffix(".png").write_bytes(cap.png())
            why = "no map change" if not moved else f"day reads {got}" if got != d else "black picture"
            log(f"states: day {d:2d} -> {day_path(d).name} ({'ok' if ok else 'FAIL: ' + why})")
    finally:
        ppsspp.quit_(proc, dbg)
    return 1 if bad else 0


def check(iso: Path, days, log=print) -> int:
    """Gate: every day state loads, keeps its day and shows a live picture."""
    exe = config.ppsspp()
    missing = [d for d in days if not day_path(d).is_file()]
    if missing:
        log(f"states: missing {', '.join(day_path(d).name for d in missing)} (run `boku4 states`)")
        return 1
    proc, dbg = ppsspp.launch(exe, iso.resolve(), config.debugger_port(), state=day_path(days[0]))
    bad = 0
    try:
        time.sleep(3)
        for d in days:
            load_state(exe, proc, dbg, day_path(d))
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
    STATES.mkdir(parents=True, exist_ok=True)
    if do_check:
        return check(iso, days)
    if base or not BASE.is_file():
        if make_base(iso):
            return 1
    return make_days(iso, days)
