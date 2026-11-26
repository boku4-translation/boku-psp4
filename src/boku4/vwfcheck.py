"""`boku4 vwf-check`: the S06 calibration gate. Mirror (src/boku4/vwf.py) vs PPSSPP, pixel for pixel.

1. The text in font/calibration.txt, wrapped by vwf.wrap, gives 30 rows; they become 10 three-row strings that replace
   the first 10 texts of the opening scene (IDS). The ISO is built with our EBOOT and font.
2. PPSSPP runs at 1x with nearest scaling (ppsspp.NATIVE_1X), so each PSP pixel is a solid
   block in the window capture. For each string: capture the frame with the text, then end the
   string at its first word in RAM and capture the background a few frames later.
3. The mirror lays out the words read back from RAM (vwf.pages) and draws its glyph sprites
   (vwf.draw) over the background. Every pixel is compared.

Captures and the per-string PNGs hold game pixels: they stay in work/vwf-check/.
"""

from __future__ import annotations

import struct
import time
from pathlib import Path

import numpy as np

from boku4 import config, vwf

LINES = config.REPO / "font" / "calibration.txt"
# Opening scene texts (voiced; each stays up as long as its voice clip). 000:03, 000:04 and 000:09
# are skipped: they come and go too fast to capture reliably.
IDS = [f"H06000:000:{k:02d}" for k in (0, 1, 2, 5, 6, 7, 8, 10, 11, 12)]
WORK = config.REPO / "work" / "vwf-check"
ISO = config.BUILD / "vwf-check.iso"
SYSDATA = config.BUILD / "font" / "sysdata.bin"
TOLERANCE = 2          # per channel: GPU blend rounding (8-bit framebuffer)
SCREEN = (272, 480)


# ---------------------------------------------------------------- inputs

def lines(path: Path = LINES) -> list[str]:
    return [ln.rstrip("\n") for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.startswith("#")]


ROWS = 30


def strings(text: list[str], cm: dict[str, int], w: vwf.Widths, box: vwf.Box,
            rows: int = ROWS) -> list[list[int]]:
    """The calibration text wrapped by vwf.wrap into rows; the first `rows` rows become strings of
    `lines_per_page` rows each (one page per string, joined by 0x8001, no end word)."""
    space = cm[" "]
    words = vwf.wrap(vwf.encode(" ".join(text), cm), space, w, box)
    out_rows: list[list[int]] = [[]]
    i = 0
    while i < len(words):
        if words[i] in (vwf.NEWLINE, vwf.PAGE):
            out_rows.append([])
            i += 2 if words[i] == vwf.PAGE else 1
            continue
        out_rows[-1].append(words[i])
        i += 1
    if len(out_rows) < rows:
        raise ValueError(f"calibration text wraps to {len(out_rows)} rows; {rows} needed")
    out = []
    for k in range(0, rows, box.lines_per_page):
        page: list[int] = []
        for j, r in enumerate(out_rows[k:k + box.lines_per_page]):
            page += ([vwf.NEWLINE] if j else []) + r
        out.append(page)
    return out


def dialogue_atlas(sysdata: Path = SYSDATA) -> tuple[np.ndarray, list[np.ndarray]]:
    """(atlas of palette indices, one 16x4 RGBA palette per page) of the dialogue font sysdata.bin[3]."""
    from boku4 import font, latinfont
    from boku4.containers import Ofs3

    inner = Ofs3(Ofs3(sysdata.read_bytes()).child(3))
    pims = [inner.child(i) for i in range(len(inner.entries)) if inner.child(i)[:4] == b"PIM2"]
    at = np.concatenate([font.pim2_4bpp(p) for p in pims], 0)
    return at, [latinfont.pim2_clut(p)[1] for p in pims]


# ---------------------------------------------------------------- the mirror's picture

def composite(bg: np.ndarray, placed, at: np.ndarray, palettes, order: str = "interleaved") -> np.ndarray:
    """The mirror's frame (vwf.draw): shadow and glyph sprites over `bg`."""
    return vwf.draw(bg, placed, at, palettes, order)


def region(box: vwf.Box) -> tuple[slice, slice]:
    """The rows the text box can touch (cells plus the shadow), full width. The rest of the
    screen animates between the two captures and is not compared."""
    return slice(box.y, box.y + (box.lines_per_page - 1) * box.line_pitch + 17), slice(0, SCREEN[1])


MAX_MASKED = 0.2      # a shot that masks more of the text rows than this is retaken


def moving(s: dict) -> np.ndarray:
    """Pixels that changed between the two text frames or the two backgrounds: the scene
    (walking characters, swaying plants), not the text."""
    d = lambda a, b: np.abs(s[a].astype(int) - s[b].astype(int)).max(axis=2) > 0
    m = d("shown", "shown2") | d("bg", "bg2")
    p = np.pad(m, 1)                    # plus a 1 px margin: motion edges blur between frames
    return np.logical_or.reduce([p[1 + dy:p.shape[0] - 1 + dy, 1 + dx:p.shape[1] - 1 + dx]
                                 for dy in (-1, 0, 1) for dx in (-1, 0, 1)])


def too_busy(s: dict, box: vwf.Box) -> bool:
    return moving(s)[region(box)].mean() > MAX_MASKED


def compare(got: np.ndarray, want: np.ndarray, box: vwf.Box, mask: np.ndarray | None = None,
            tol: int = TOLERANCE) -> tuple[int, int, int]:
    """(pixels in the text region off by more than tol, worst difference, pixels masked)."""
    r = region(box)
    d = np.abs(got[r].astype(int) - want[r].astype(int)).max(axis=2)
    m = np.zeros(d.shape, bool) if mask is None else mask[r]
    d[m] = 0
    return int((d > tol).sum()), int(d.max()), int(m.sum())


# ---------------------------------------------------------------- PPSSPP

def frame(cap) -> np.ndarray:
    """Window capture -> the PSP frame (272, 480, 3) RGB; checks the blocks are solid."""
    a = np.frombuffer(cap.bgra, np.uint8).reshape(cap.height, cap.width, 4)[..., 2::-1]
    # DisplayIntegerScale: the largest whole scale that fits, centred in the client area.
    s = min(cap.width // SCREEN[1], cap.height // SCREEN[0])
    if s < 1:
        raise RuntimeError(f"window {cap.width}x{cap.height} is smaller than 480x272")
    x0, y0 = (cap.width - s * SCREEN[1]) // 2, (cap.height - s * SCREEN[0]) // 2
    a = a[y0:y0 + s * SCREEN[0], x0:x0 + s * SCREEN[1]]
    blocks = a.reshape(SCREEN[0], s, SCREEN[1], s, 3)
    if (blocks.max(axis=(1, 3)) != blocks.min(axis=(1, 3))).any():
        raise RuntimeError("capture is filtered (blocks not solid): check ppsspp.NATIVE_1X")
    return np.ascontiguousarray(blocks[:, 0, :, 0])


def text_item(dbg, ptr: int) -> int | None:
    """The text item drawing string `ptr` (research/renderer.md: msg obj +0xC -> +8 -> +0x10 list)."""
    from boku4 import smoke

    obj = dbg.read_u32(smoke.MSG_OBJ)
    ts = dbg.read_u32(dbg.read_u32(obj + 0xC) + 8)
    it, n = dbg.read_u32(ts + 0x10), 0
    while smoke.RAM_LO <= it < smoke.RAM_HI and n < 512:
        b = dbg.read(it, 0x3C)
        if int.from_bytes(b[8:12], "little") == ptr:
            return it
        it, n = int.from_bytes(b[4:8], "little"), n + 1
    return None


def read_words(dbg, ptr: int, limit: int = 1024) -> list[int]:
    raw = dbg.read(ptr, limit * 2)
    out = []
    for k in range(limit):
        v = int.from_bytes(raw[2 * k:2 * k + 2], "little")
        if v == vwf.END:
            break
        out.append(v)
    return out


def capture_all(iso: Path, wanted: list[list[int]], settle: float, log=print,
                timeout: float = 60.0, press_after: float = 8.0) -> dict[int, dict]:
    """Play the scene and shoot every string whose words are in `wanted`: {index: shot}."""
    from boku4 import ppsspp, smoke

    index = {tuple(wd): k for k, wd in enumerate(wanted)}
    exe = config.ppsspp()
    proc, dbg = ppsspp.launch(exe, iso.resolve(), config.debugger_port(), graphics=ppsspp.NATIVE_1X,
                              general=ppsspp.WINDOW_3X)
    shots: dict[int, dict] = {}
    try:
        ptr = smoke.to_first_dialogue(dbg)
        seen: set[int] = set()
        t_last = t_press = time.monotonic()
        while len(shots) < len(wanted):
            if time.monotonic() - t_last > timeout:
                log(f"vwf-check: only {len(shots)} of {len(wanted)} strings came up")
                break
            if ptr is None or ptr in seen:
                time.sleep(0.05)
                ptr = smoke.current_string(dbg)
                if time.monotonic() - t_press > press_after:  # an unvoiced string waits for us
                    dbg.press("circle", 6)
                    t_press = time.monotonic()
                continue
            # The opening scene is voiced and advances by itself (some strings stay up ~1 s), so
            # freeze the CPU while capturing. The first frame with the text lags the pointer.
            seen.add(ptr)
            if tuple(read_words(dbg, ptr)) not in index:   # not one this pass still needs
                continue
            time.sleep(settle)
            # Once a press has switched the message to manual mode the page types out (S07,
            # research/renderer.md "Typewriter"): wait for the reveal to finish (+0x3C 0 or 3).
            t_rev = time.monotonic()
            while time.monotonic() - t_rev < 12.0:
                obj = dbg.read_u32(smoke.MSG_OBJ)
                if dbg.read(obj + 0x3C, 1)[0] in (0, 3):
                    break
                time.sleep(0.05)
            time.sleep(0.1)
            shot = _shoot(dbg, proc, ptr)
            t_last = t_press = time.monotonic()
            if shot is None:
                log(f"vwf-check: string at 0x{ptr:08X} went away before the capture")
                continue
            k = index.get(tuple(shot["words"]))
            if k is not None:
                shots[k] = shot
                del index[tuple(shot["words"])]
    finally:
        ppsspp.quit_(proc, dbg)
    return shots


def _showing(dbg, ptr: int) -> bool:
    """The message object still points at `ptr` (works while its first word is blanked)."""
    from boku4 import smoke

    obj = dbg.read_u32(smoke.MSG_OBJ)
    return smoke.RAM_LO <= obj < smoke.RAM_HI and dbg.read_u32(obj + smoke.MSG_STR) == ptr


def _paused_frame(dbg, proc, ptr: int) -> np.ndarray | None:
    """The frame on screen while the CPU is paused, or None if `ptr` is no longer up."""
    from boku4 import ppsspp

    dbg.pause()
    try:
        return frame(ppsspp.capture_window(proc.pid)) if _showing(dbg, ptr) else None
    finally:
        dbg.resume()


def _background(dbg, proc, ptr: int) -> np.ndarray | None:
    """Text items are rebuilt from the string every frame, so a hide flag does not stick. End the
    string at its first word instead, take the frame a few frames later, then put the word back."""
    first = dbg.read(ptr, 2)
    dbg.write(ptr, vwf.END.to_bytes(2, "little"))
    try:
        time.sleep(0.1)
        return _paused_frame(dbg, proc, ptr)
    finally:
        dbg.write(ptr, first)


def _shoot(dbg, proc, ptr: int) -> dict | None:
    """Text, background, text, background. The repeats show what animated meanwhile; if the
    string (a short voice clip) is gone before them, the shot keeps its first pair unmasked."""
    words = read_words(dbg, ptr)
    shown = _paused_frame(dbg, proc, ptr)
    if shown is None:
        return None
    bg = _background(dbg, proc, ptr)
    if bg is None:
        return None
    time.sleep(0.1)
    shown2 = _paused_frame(dbg, proc, ptr)
    bg2 = _background(dbg, proc, ptr) if shown2 is not None else None
    if shown2 is None or bg2 is None:
        shown2, bg2 = shown, bg
    return {"ptr": ptr, "words": words, "shown": shown, "bg": bg, "shown2": shown2, "bg2": bg2}


# ---------------------------------------------------------------- verb

def prepare(log=print) -> list[list[int]]:
    from boku4 import build, latinfont

    if not SYSDATA.is_file():
        latinfont.run(True, False)
    cm = latinfont.load_charmap()
    w, box = vwf.Widths.load(), vwf.Box.load()
    strs = strings(lines(), cm, w, box)
    if len(strs) > len(IDS):
        raise ValueError(f"{len(strs)} strings but only {len(IDS)} slots")
    texts = {i: vwf.notation(s) for i, s in zip(IDS, strs)}
    build.build(config.iso(), ISO, "null", with_eboot=True, texts=texts, with_font=True)
    log(f"vwf-check: built {ISO.name} with {len(strs)} strings")
    return strs


def run(rebuild: bool = True, settle: float = 0.25, reuse: bool = False, passes: int = 3,
        log=print) -> int:
    """`reuse`: compare the shots saved by the last run again (after a change to the mirror)."""
    WORK.mkdir(parents=True, exist_ok=True)
    if reuse:
        from boku4 import latinfont
        strs = strings(lines(), latinfont.load_charmap(), vwf.Widths.load(), vwf.Box.load())
    elif rebuild or not ISO.is_file():
        strs = prepare(log)
    else:
        from boku4 import latinfont
        strs = strings(lines(), latinfont.load_charmap(), vwf.Widths.load(), vwf.Box.load())
    w, box = vwf.Widths.load(), vwf.Box.load()
    at, pals = dialogue_atlas()
    fields = ("words", "shown", "bg", "shown2", "bg2")
    if reuse:
        z = np.load(WORK / "shots.npz")
        shots = {k: {f: z[f"{k}_{f}"] for f in fields} for k in range(len(strs)) if f"{k}_words" in z}
    else:
        shots: dict[int, dict] = {}
        for _ in range(passes):          # a short clip can end before its capture: play again
            missing = [k for k in range(len(strs)) if k not in shots]
            if not missing:
                break
            got = capture_all(ISO, [strs[k] for k in missing], settle, log)
            for j, shot in got.items():
                if too_busy(shot, box):
                    log(f"vwf-check: string {missing[j] + 1}: the scene moved over the text; retaking")
                else:
                    shots[missing[j]] = shot
        np.savez_compressed(WORK / "shots.npz", **{f"{k}_{f}": np.asarray(s[f])
                                                     for k, s in shots.items() for f in fields})
    bad = 0
    for k, want_words in enumerate(strs):
        s = shots.get(k)
        if s is None:
            log(f"string {k + 1:2d}: never captured ({IDS[k]})")
            bad += 1
            continue
        placed = vwf.pages(want_words, w, box)[0]
        want = composite(s["bg"], placed, at, pals)
        n_off, worst, n_masked = compare(s["shown"], want, box, moving(s))
        _write_png(WORK / f"{k + 1:02d}-diff.png", s["shown"], want)
        log(f"string {k + 1:2d}: {len(placed):3d} glyphs, {n_off:4d} px off (worst {worst:3d}), "
            f"{n_masked:4d} px masked (scene animation)")
        bad += n_off > 0
    rows = ROWS
    log(f"vwf-check: {'PASS' if not bad else 'FAIL'}: {rows} rows in {len(strs)} strings, "
        f"{bad} string(s) off (tolerance {TOLERANCE})")
    return 0 if not bad else 1


def _write_png(path: Path, got: np.ndarray, want: np.ndarray) -> None:
    """Capture | mirror | difference (x4), stacked, cropped to the text box rows."""
    from boku4.ppsspp import _png

    y0, y1 = 180, 272
    d = np.clip(np.abs(got.astype(int) - want.astype(int)) * 4, 0, 255).astype(np.uint8)
    img = np.concatenate([got[y0:y1], want[y0:y1], d[y0:y1]], 0)
    path.write_bytes(_png(img.shape[1], img.shape[0], [r.tobytes() for r in img]))
