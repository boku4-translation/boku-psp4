"""`boku4 menus`: menu screenshot sweeps in PPSSPP (S08 exit gate; research/harness.md "Menu sweeps").

A sweep loads a savestate made on the tested ISO, optionally writes memory (pokes), then plays a button
sequence and captures the window at named steps. Captures go to work/menus/<sweep>/NN-<name>.png
(game pixels: work/ only).

Step notation, one per argument or one per item of a named sweep:
    button:wait[:name]   press `button` (4 frames), wait `wait` seconds, capture as `name` if given
    w:wait[:name]        just wait
Buttons: cross circle square triangle up down left right start select ltrigger rtrigger.
Pokes: `addr=hexbytes` (virtual address, bytes written as given) or `gs+off=hexbytes` (relative to the
game state pointer at 0x08AC5BDC). Savestates go stale across rebuilds that move files: make the state on
the same ISO (research/renderer.md).
"""

from __future__ import annotations

import time
from pathlib import Path

from boku4 import config, ppsspp

OUT = config.WORK / "menus"
GAME_STATE = 0x08AC5BDC
BASE_STATE = config.WORK / "states" / "en-base.ppst"

# Named sweeps: (state, pokes, steps). The English base state stands in Boku's room on day 1, by the desk.
SWEEPS: dict[str, tuple[Path, list[str], list[str]]] = {
    "desk": (BASE_STATE, [], ["w:1:field", "square:2.5:desk", "circle:4:diary", "triangle:2.5:back"]),
}


def parse_step(s: str) -> tuple[str, float, str | None]:
    p = s.split(":")
    if len(p) not in (2, 3):
        raise ValueError(f"step {s!r}: want button:wait[:name]")
    return p[0], float(p[1]), (p[2] if len(p) == 3 and p[2] else None)


def parse_poke(s: str) -> tuple[bool, int, bytes]:
    """(relative to the game state, address or offset, bytes)."""
    addr, _, data = s.partition("=")
    rel = addr.startswith("gs+")
    return rel, int(addr[3:] if rel else addr, 16), bytes.fromhex(data)


def run(name: str | None, steps: list[str], state: Path | None, iso: Path | None, pokes: list[str],
        log=print) -> int:
    if name and name in SWEEPS and not steps:
        st, pk, steps = SWEEPS[name]
        state, pokes = state or st, pk + pokes
    elif not steps:
        log(f"menus: no steps (named sweeps: {', '.join(SWEEPS)})")
        return 1
    name = name or "adhoc"
    parsed = [parse_step(s) for s in steps]
    state = state or BASE_STATE
    iso = iso or config.BUILD / "boku4-en.iso"
    if not state.is_file():
        log(f"menus: no state {state} (make it on {iso.name}: see research/harness.md)")
        return 1
    out = OUT / name
    out.mkdir(parents=True, exist_ok=True)
    exe = config.ppsspp()
    proc, dbg = ppsspp.launch(exe, iso.resolve(), config.debugger_port(), state=state)
    try:
        time.sleep(2.5)
        gs = dbg.read_u32(GAME_STATE)
        for p in pokes:
            rel, a, data = parse_poke(p)
            dbg.write(gs + a if rel else a, data)
        for k, (button, wait, cap) in enumerate(parsed):
            if button != "w":
                dbg.press(button, 4)
            time.sleep(wait)
            if cap:
                path = out / f"{k:02d}-{cap}.png"
                path.write_bytes(ppsspp.capture_window(proc.pid).png())
                log(f"menus: {path}")
    finally:
        ppsspp.quit_(proc, dbg)
    return 0
