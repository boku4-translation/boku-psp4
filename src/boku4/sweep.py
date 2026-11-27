"""`boku4 sweep`: reach the first dialogue of each day state and capture it (S10, from the S09 script).

For each day the matching state set (`boku4 states <iso>`, refused when made from another ISO) is
loaded; Boku walks a fixed route and then random legs while circle is pressed, until the RAM
dialogue detector (`smoke.current_string`) fires or the per-day budget runs out. Output in
work/sweep/: dayNN.png (dayNN-none.png when no dialogue), sheet.png (labelled contact sheet) and
sheet_partN.png (two rows each, readable at full size). Captures hold game pixels: work/ only.
"""

from __future__ import annotations

import random
import time
from pathlib import Path

from boku4 import config, ppsspp, smoke, states

OUT = config.WORK / "sweep"
BUDGET = 100.0
# the fixed opening route (analog x/y, seconds), then random legs
LEGS = [((1, 0), 3), ((0.6, -0.8), 3), ((0, -1), 3), ((-1, 0), 3), ((0, -1), 3), ((-1, 0), 3),
        ((0, -1), 3), ((1, 0), 4), ((0, -1), 3), ((1, 0), 4)]
RANDOM_DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (-0.7, 0.7)]
TILE_W, TILE_H, COLS, PART_ROWS = 480, 272, 4, 2


def parse_days(spec: str | None) -> list[int]:
    """'1-31', '3,5,9-12' -> sorted day list (1-31)."""
    if not spec:
        return list(states.DAYS)
    days: set[int] = set()
    for part in spec.split(","):
        a, _, b = part.strip().partition("-")
        days.update(range(int(a), int(b or a) + 1))
    bad = [d for d in days if d not in states.DAYS]
    if bad:
        raise ValueError(f"days out of range 1-31: {sorted(bad)}")
    return sorted(days)


def _safe(f, *a):
    for _ in range(2):
        try:
            return f(*a)
        except Exception:
            time.sleep(1)
    return None


def reach_dialogue(proc, dbg, budget: float = BUDGET) -> int | None:
    """Walk and press circle until a dialogue string is live; its pointer, or None at the budget."""
    t0 = time.monotonic()
    ptr = None
    i = 0
    while time.monotonic() - t0 < budget and ptr is None:
        (x, y), secs = LEGS[i] if i < len(LEGS) else (random.choice(RANDOM_DIRS), 2.5)
        i += 1
        _safe(dbg.analog, x, y)
        t1 = time.monotonic()
        while time.monotonic() - t1 < secs:
            time.sleep(0.3)
            _safe(dbg.press, "circle", 4)
            ptr = _safe(smoke.current_string, dbg)
            if ptr:
                break
    _safe(dbg.analog, 0, 0)
    return ptr


def sweep_day(exe: Path, proc, dbg, iso: Path, day: int, out: Path, log=print) -> bool:
    states.load_state(exe, proc, dbg, states.day_path(day, iso))
    t0 = time.monotonic()
    ptr = reach_dialogue(proc, dbg)
    if ptr is None:
        log(f"day {day}: no dialogue reached")
        (out / f"day{day:02d}-none.png").write_bytes(ppsspp.capture_window(proc.pid).png())
        return False
    time.sleep(2.5)                 # let the text finish typing
    (out / f"day{day:02d}.png").write_bytes(ppsspp.capture_window(proc.pid).png())
    try:
        text = ascii(smoke._decode(dbg, ptr)[:70])
    except Exception:
        text = "?"
    log(f"day {day}: dialogue at {time.monotonic() - t0:.0f}s {text}")
    return True


def contact_sheet(out: Path, days: list[int]) -> list[Path]:
    """sheet.png (all tiles, 4 columns) plus sheet_partN.png of two rows each when there are more."""
    from PIL import Image, ImageDraw

    tiles = []
    for d in days:
        f, none = out / f"day{d:02d}.png", False
        if not f.is_file():
            f, none = out / f"day{d:02d}-none.png", True
        if not f.is_file():
            continue            # the day errored before any capture
        im = Image.open(f).convert("RGB").resize((TILE_W, TILE_H), Image.LANCZOS)
        dr = ImageDraw.Draw(im)
        dr.rectangle((0, 0, 170 if none else 60, 14), fill=(0, 0, 0))
        dr.text((3, 2), f"day {d}" + (" (no dialogue)" if none else ""), fill=(255, 255, 0))
        tiles.append(im)
    if not tiles:
        return []
    rows = -(-len(tiles) // COLS)
    sheet = Image.new("RGB", (TILE_W * COLS, TILE_H * rows))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % COLS) * TILE_W, (i // COLS) * TILE_H))
    written = [out / "sheet.png"]
    sheet.save(written[0])
    if rows > PART_ROWS:
        for k in range(0, rows, PART_ROWS):
            p = out / f"sheet_part{k // PART_ROWS + 1}.png"
            sheet.crop((0, k * TILE_H, TILE_W * COLS, min(rows, k + PART_ROWS) * TILE_H)).save(p)
            written.append(p)
    return written


def run(iso: Path | None, days_spec: str | None, out: Path | None, log=print) -> int:
    iso = iso or config.BUILD / "boku4-en.iso"
    out = out or OUT
    days = parse_days(days_spec)
    try:
        states.require_matching(iso)
    except states.StaleStates as e:
        log(f"sweep: {e}")
        return 1
    missing = [d for d in days if not states.day_path(d, iso).is_file()]
    if missing:
        log(f"sweep: no state for day(s) {missing} (run `uv run boku4 states {iso}`)")
        return 1
    out.mkdir(parents=True, exist_ok=True)
    for d in days:              # stale captures from an earlier sweep would mislabel the sheet
        for f in (out / f"day{d:02d}.png", out / f"day{d:02d}-none.png"):
            f.unlink(missing_ok=True)
    exe = config.ppsspp()
    hit: list[int] = []
    miss: list[int] = []
    for d in days:
        proc = dbg = None
        try:
            proc, dbg = ppsspp.launch(exe, iso.resolve(), config.debugger_port(),
                                      state=states.day_path(d, iso))
            time.sleep(3)
            (hit if sweep_day(exe, proc, dbg, iso, d, out, log) else miss).append(d)
        except Exception as e:
            log(f"day {d}: error {type(e).__name__} {e}")
            miss.append(d)
        finally:
            if proc:
                try:
                    ppsspp.quit_(proc, dbg)
                except Exception:
                    pass
    for p in contact_sheet(out, days):
        log(f"sweep: wrote {p}")
    log(f"sweep: {len(hit)}/{len(days)} days reached dialogue")
    if miss:
        log(f"sweep: no dialogue: {', '.join(map(str, miss))}")
    return 0
