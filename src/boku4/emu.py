"""`boku4 emu`: boot an ISO in PPSSPP, wait, capture the window, quit.

Captures (and their .thumb signatures) contain the game's pixels: they live in
work/ and are never committed.
"""

from __future__ import annotations

import time
from pathlib import Path

from boku4 import config, ppsspp


def shot(iso: Path, out: Path, wait: float, compare: Path | None, threshold: float) -> int:
    exe = config.ppsspp()
    proc, dbg = ppsspp.launch(exe, iso.resolve(), config.debugger_port())
    try:
        game = dbg.status().get("game") or {}
        print(f"emu: running {game.get('id')} v{game.get('version')}; capturing in {wait:.0f}s")
        time.sleep(wait)
        cap = ppsspp.capture_window(proc.pid)
    finally:
        ppsspp.quit_(proc, dbg)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(cap.png())
    thumb = cap.thumbnail()
    out.with_suffix(".thumb").write_bytes(thumb)
    print(f"emu: wrote {out} ({cap.width}x{cap.height})")
    if compare is None:
        return 0
    ref = compare.read_bytes() if compare.suffix == ".thumb" else compare.with_suffix(".thumb").read_bytes()
    dist = ppsspp.thumb_distance(thumb, ref)
    ok = dist <= threshold
    print(f"emu: distance to {compare.name} = {dist:.1f} (threshold {threshold}) -> {'MATCH' if ok else 'DIFFERENT'}")
    return 0 if ok else 1
