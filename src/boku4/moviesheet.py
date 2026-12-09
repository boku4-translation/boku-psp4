"""`boku4 movie-sheets`: play each movie in PPSSPP and screenshot it once a second (S14 exit gate).

How: boot a new game; the opening calls the movie player (PLAYER, a0 = the movie table's record
index: research/surfaces.md "Voice", movie audio). At its entry we set a0 and MOVIE_IDX to the
wanted movie, then catch the first successful GetVideoData (AFTER_GET, s0 = the player
object) and follow its display pts (player +0x50, 90 kHz) to capture one window shot per second.
Each movie gets work/movies/<lang>/<movie>/NNN.png and sheet.png (thumbnails labelled with the
second and the cue that should be on screen). Captures hold the game's pixels: work/ only.
"""

from __future__ import annotations

import struct
import time
from pathlib import Path

from boku4 import config, ppsspp

PLAYER = 0x089292D0       # movie player entry (vaddr), a0 = movie index; plays it to the end
MOVIE_IDX = 0x08ADE3B4    # MovieProc's index (its only caller passes this); asm/subs.asm picks cues by it
AFTER_GET = 0x089283A4    # after jal scePsmfPlayerGetVideoData in the video update (v0 = 0: a frame)
PTS = 0x50                # player object: display pts (90 kHz)
MOVIES = {"mv01": 0, "mv03": 1, "mv02_1": 2, "mv02_2": 3, "mv02_3": 4, "mv02_4": 5, "mv02_5": 6}
THUMB = (240, 136)
EDGE = 0.2                # seconds near a cue's start or end where the shot may show either (capture lag)
SHOWN, NONE = 150, 40     # outlined fill pixels in a band: at least SHOWN = a cue is drawn, under NONE = none is
# (between: a short line, or the burned-in credits' white shadowed text)
ACROSS = 10


def _regs(dbg: ppsspp.Debugger) -> dict[str, int]:
    out = {}
    for cat in dbg.call("cpu.getAllRegs")["categories"]:
        if cat["name"] == "GPR":
            out.update(zip(cat["registerNames"], cat["uintValues"]))
    return out


def _stepping(dbg: ppsspp.Debugger) -> bool:
    return bool(dbg.call("cpu.status").get("stepping"))


def _wait_break(dbg: ppsspp.Debugger, timeout: float, press: bool) -> bool:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        time.sleep(0.25)
        if _stepping(dbg):
            return True
        if press:                     # tap through the title and new game (S15: was every 2.5 s)
            dbg.tap("circle")
    return False


def capture(iso: Path, movie: str, out: Path, log=print, watch: bool = False) -> list[tuple[int, float]]:
    """Play `movie`, write out/NNN.png for each second; returns (second, pts seconds) shot.
    `watch`: no shots (for a person watching with sound), only wait for the movie's end."""
    exe = config.ppsspp()
    proc, dbg = ppsspp.launch(exe, iso.resolve(), config.debugger_port())
    shots: list[tuple[int, float]] = []
    try:
        dbg.call("cpu.breakpoint.add", address=PLAYER, enabled=True)
        if not _wait_break(dbg, 240, press=True):
            raise SystemExit(f"movie-sheets: the movie player was not reached ({movie})")
        dbg.call("cpu.breakpoint.remove", address=PLAYER)
        dbg.call("cpu.setReg", category=0, register=4, value=MOVIES[movie])
        dbg.write_u32(MOVIE_IDX, MOVIES[movie])
        if _regs(dbg)["a0"] != MOVIES[movie]:
            raise SystemExit("movie-sheets: could not set a0")
        dbg.call("cpu.breakpoint.add", address=AFTER_GET, enabled=True)
        dbg.resume()
        while True:
            if not _wait_break(dbg, 30, press=False):
                raise SystemExit(f"movie-sheets: no video frame ({movie})")
            r = _regs(dbg)
            if r["v0"] == 0:
                break
            dbg.resume()
        player = r["s0"]
        dbg.call("cpu.breakpoint.remove", address=AFTER_GET)
        dbg.resume()
        out.mkdir(parents=True, exist_ok=True)
        sec, last, still = 0, -1, time.monotonic()
        while True:
            pts = struct.unpack("<I", dbg.read(player + PTS, 4))[0]
            if pts != last:
                last, still = pts, time.monotonic()
            elif time.monotonic() - still > 3:
                break  # the movie has ended
            if watch or pts < last or pts / 90000 < sec:
                time.sleep(0.5 if watch else 0.03)
                continue
            (out / f"{sec:03d}.png").write_bytes(ppsspp.capture_window(proc.pid).png())
            shots.append((sec, pts / 90000))
            sec += 1
    finally:
        ppsspp.quit_(proc, dbg)
    log(f"movie-sheets: {movie}: {len(shots)} shots -> {out}")
    return shots


def sheet(out: Path, movie: str, shots: list[tuple[int, float]], cues: list) -> Path:
    from PIL import Image, ImageDraw

    rows = (len(shots) + ACROSS - 1) // ACROSS
    tw, th = THUMB
    lab = 14
    img = Image.new("RGB", (tw * ACROSS, (th + lab) * rows), (24, 24, 24))
    d = ImageDraw.Draw(img)
    for k, (sec, at) in enumerate(shots):
        x, y = (k % ACROSS) * tw, (k // ACROSS) * (th + lab)
        img.paste(Image.open(out / f"{sec:03d}.png").convert("RGB").resize(THUMB), (x, y + lab))
        on = [c.id.rsplit(":", 1)[1] for c in cues if c.start <= at < c.end]
        d.text((x + 3, y + 1), f"{at:6.2f}s  {' '.join(on)}", fill=(255, 230, 120) if on else (160, 160, 160))
    path = out / "sheet.png"
    img.save(path)
    return path


def ink(png: Path) -> dict[str, int]:
    """Outlined subtitle pixels in the speech band (bottom) and the lyric band (top) of a shot:
    pixels of the cue's fill colour with a dark outline or shadow 2-4 px below."""
    import numpy as np
    from PIL import Image

    from boku4 import subtitles

    im = np.asarray(Image.open(png).convert("RGB")).astype(int)
    h = im.shape[0]

    def band(y0: float, y1: float, rgb: tuple[int, int, int]) -> int:
        b = im[int(h * y0):int(h * y1)]
        r, g, bl = b[..., 0], b[..., 1], b[..., 2]
        fill = (abs(r - rgb[0]) < 30) & (abs(g - rgb[1]) < 30) & (abs(bl - rgb[2]) < 40)
        dark = (r + g + bl) < 150
        return int((fill[:-4] & (dark[2:-2] | dark[3:-1] | dark[4:])).sum())

    return {"speech": band(0.82, 0.985, subtitles.FILL["speech"]),
            "lyric": band(0.01, 0.15, subtitles.FILL["lyric"]),
            "sign": band(0.01, 0.15, subtitles.FILL["speech"])}


def check(out: Path, shots: list[tuple[int, float]], cues: list) -> list[str]:
    """Shots whose drawn subtitles disagree with the cue table (away from cue edges): to look at."""
    bad = []
    for sec, at in shots:
        if any(abs(at - t) < EDGE for c in cues for t in (c.start, c.end)):
            continue
        got_ink = ink(out / f"{sec:03d}.png")
        kinds = {c.kind for c in cues if c.start <= at < c.end}
        # a credit caption is drawn in the speech band with the speech colours (D-041): its ink is not "extra";
        # while a credit card is up, the card's own burned-in white text can fill the top band (D-046.4)
        drawn = kinds | ({"speech", "sign"} if "credit" in kinds else set())
        for kind, got in got_ink.items():
            if kind in kinds and got < NONE:
                bad.append(f"{at:.2f}s {kind} missing (ink {got})")
            elif kind not in drawn and got >= SHOWN:
                bad.append(f"{at:.2f}s {kind} extra (ink {got})")
    return bad


def run(iso: Path, movies: list[str], lang: str, log=print, watch: bool = False) -> int:
    from boku4 import subtitles, translation

    rows = {r.id: r for r in translation.parse(translation.lang_dir(lang) / subtitles.FILES["movie"])}
    allc = [c for c in subtitles.cues()       # the cues the overlay draws (as subtitles.pack)
            if c.id in rows and rows[c.id].text and rows[c.id].text != translation.EMPTY]
    for m in movies:
        if m not in MOVIES:
            raise SystemExit(f"movie-sheets: unknown movie {m} (one of {', '.join(MOVIES)})")
    fails = 0
    for m in movies:
        if watch:
            capture(iso, m, config.WORK / "movies" / lang / m, log, watch=True)
            continue
        out = config.WORK / "movies" / lang / m
        for p in out.glob("*.png"):
            p.unlink()
        shots = capture(iso, m, out, log)
        cues = [c for c in allc if c.id.split(":")[1] == m]
        path = sheet(out, m, shots, cues)
        covered = sum(1 for c in cues if any(c.start <= at < c.end for _, at in shots))
        log(f"movie-sheets: {m}: {len(cues)} cues, {covered} caught in a shot -> {path}")
        bad = check(out, shots, cues)
        for b in bad:
            log(f"movie-sheets: {m}: look at {b}")
        fails += bool(bad)
    return 1 if fails else 0
