"""`boku4 smoke`: boot an ISO, play a scripted input path to the first dialogue,
detect it from RAM and capture it. Research: research/harness.md.

Path (new game): circle through title, new game and name entry; START skips the
opening movie; the first field scene opens with a dialogue.
Detection: the message object pointed to by MSG_OBJ holds a pointer to the
string being shown at +MSG_STR; while a dialogue is up it points into the map's
event data and the first u16 there is a glyph index.
Captures hold game pixels and stay in work/.
"""

from __future__ import annotations

import time
from pathlib import Path

from boku4 import config, ppsspp

MSG_OBJ = 0x08ADC584   # static global (EBOOT bss, vaddr) -> message object
MSG_STR = 0x20         # field: pointer to the current string (u16 glyph indices)
RAM_LO, RAM_HI = 0x08800000, 0x0A000000
MAX_GLYPH = 0x7FF      # any cell of the two font pages (our Latin cells reach 0x7FF)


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


def run(iso: Path, out: Path, timeout: float = 150.0, log: bool = False,
        save_state: Path | None = None, advance: int = 0) -> int:
    """`advance`: after the first dialogue, press on through that many more strings,
    capturing and decoding each into <out stem>-1.png/.txt, -2, ..."""
    exe = config.ppsspp()
    proc, dbg = ppsspp.launch(exe, iso.resolve(), config.debugger_port())
    t0 = time.monotonic()
    try:
        found = to_first_dialogue(dbg, timeout, log)
        if found is not None:
            time.sleep(2.0)   # let the text finish typing out
        if found is None:
            print(f"smoke: no dialogue within {timeout:.0f}s")
            return 1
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
    """Play the new-game path until the first dialogue string is up; its address or None."""
    t0 = time.monotonic()
    k = 0
    while time.monotonic() - t0 < timeout:
        time.sleep(0.5)
        ptr = current_string(dbg)
        if log:
            obj = dbg.read_u32(MSG_OBJ)
            print(f"smoke: t={time.monotonic() - t0:5.1f}s obj={obj:08X} str={ptr and hex(ptr)}")
        if ptr is not None:
            return ptr
        k += 1
        if k % 5 == 0:        # one press every 2.5 s
            presses = k // 5
            dbg.press("start" if presses > 12 and presses % 2 else "circle", 6)
    return None


def _next_string(dbg: ppsspp.Debugger, prev: int, timeout: float = 30.0) -> int | None:
    """Press circle until the message object shows a different string; let it type out."""
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        dbg.press("circle", 6)
        time.sleep(1.0)
        ptr = current_string(dbg)
        if ptr is not None and ptr != prev:
            time.sleep(2.0)
            return ptr
    return None


def _decode(dbg: ppsspp.Debugger, ptr: int) -> str:
    """The string decoded with glyphs.tsv (written next to the capture, in work/)."""
    from boku4 import font, textscan

    raw = dbg.read(ptr, 512)
    vals = [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]
    table = {i: c for i, (c, _) in font.load_table().items()} if font.TABLE.is_file() else {}
    return textscan.decode(vals, table)
