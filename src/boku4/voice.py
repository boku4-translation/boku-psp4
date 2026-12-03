"""Voice and sound decode (S14): every SGXD bank under cdimg/sound -> work/voice/.

vgmstream runs as a separate program. Each distinct clip (by PCM hash) is written once
to work/voice/wav/<name>.wav; work/voice/clips.tsv lists every clip of every bank with
its hash, wav file and how the game text uses it. Everything here is game audio or
derived from it: work/ only, never committed.
"""

from __future__ import annotations

import csv
import hashlib
import shutil
import subprocess
import sys
import tempfile
import wave
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from boku4 import config

SOUND = config.DISC / "cdimg" / "sound"
OUT = config.WORK / "voice"
COLUMNS = ["bank", "index", "name", "seconds", "channels", "sha1", "wav", "kind", "texts", "first_text"]


@dataclass
class Clip:
    bank: str  # path under cdimg/sound, e.g. voice/EV003501.sgd
    index: int  # subsong, 1-based
    name: str
    seconds: float
    channels: int
    sha1: str
    tmp: Path
    wav: str = ""
    kind: str = ""
    texts: int = 0
    first_text: str = ""


def _decode_bank(vgm: Path, bank: Path, tmp: Path) -> list[Clip]:
    """Decode every subsong of one bank into tmp/<n>__<name>.wav and read them back."""
    rel = bank.relative_to(SOUND).as_posix()
    d = tmp / rel.replace("/", "_")
    d.mkdir(parents=True)
    # -S 0: all subsongs; -i: loops played once (BGM); the name holds index and stream name.
    # A bank with unnamed streams makes ?n expand to the whole input path (an invalid file
    # name), so those are decoded again by index and named <bank stem>_<index>.
    r = subprocess.run([str(vgm), "-S", "0", "-i", "-o", str(d / "?04s__?n.wav"), str(bank)],
                       capture_output=True, text=True, errors="replace")
    if not any(d.glob("*.wav")):
        r = subprocess.run([str(vgm), "-S", "0", "-i", "-o", str(d / "?04s.wav"), str(bank)],
                           capture_output=True, text=True, errors="replace")
    clips = []
    for w in sorted(d.glob("*.wav")):
        idx, _, name = w.stem.partition("__")
        name = name or f"{bank.stem}_{int(idx) or 1:02d}"
        with wave.open(str(w), "rb") as f:
            frames, rate, ch = f.getnframes(), f.getframerate(), f.getnchannels()
            pcm = f.readframes(frames)
        clips.append(Clip(rel, int(idx) or 1, name, round(frames / rate, 3), ch,
                          hashlib.sha1(pcm).hexdigest(), w))
    if not clips:
        raise RuntimeError(f"vgmstream decoded nothing from {rel}: {r.stderr.strip()[:200]}")
    return clips


def _kind(clip: Clip) -> str:
    top = clip.bank.split("/")[0]
    if top != "voice":
        return top  # bgm, aq, se
    return "text" if clip.texts else ("voice-only" if Path(clip.bank).name.startswith("EV") else "bank-only")


def _texts_by_voice() -> dict[str, list[str]]:
    ja = config.WORK / "text" / "ja.tsv"
    if not ja.is_file():
        raise config.ConfigError("work/text/ja.tsv missing: run `boku4 extract` first")
    out: dict[str, list[str]] = {}
    with ja.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row.get("voice"):
                out.setdefault(row["voice"], []).append(row["id"])
    return out


def run(only: str | None = None, jobs: int = 8) -> int:
    vgm = config.path("tools", "vgmstream")
    banks = sorted(b for b in SOUND.rglob("*.sgd") if not only or only in b.relative_to(SOUND).as_posix())
    if not banks:
        print("boku4 voice: no banks under disc/cdimg/sound (run `boku4 import`)", file=sys.stderr)
        return 1
    texts = _texts_by_voice()
    wavdir = OUT / "wav"
    wavdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="boku4-voice-") as t:
        tmp = Path(t)
        with ThreadPoolExecutor(jobs) as ex:
            clips = [c for cs in ex.map(lambda b: _decode_bank(vgm, b, tmp), banks) for c in cs]
        # one wav per distinct PCM; the clip's own name unless another sound already has it
        by_hash: dict[str, str] = {}
        taken: dict[str, str] = {}
        for c in clips:
            if c.sha1 not in by_hash:
                fname = f"{c.name}.wav"
                if taken.get(fname, c.sha1) != c.sha1:
                    fname = f"{c.name}__{Path(c.bank).stem}.wav"
                taken[fname] = c.sha1
                by_hash[c.sha1] = fname
                shutil.copyfile(c.tmp, wavdir / fname)
            c.wav = by_hash[c.sha1]
            ids = texts.get(c.name, [])
            c.texts, c.first_text = len(ids), (ids[0] if ids else "")
            c.kind = _kind(c)
    table = OUT / ("clips.tsv" if not only else "clips-partial.tsv")
    with table.open("w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(COLUMNS) + "\n")
        for c in clips:
            f.write("\t".join(str(getattr(c, k)) for k in COLUMNS) + "\n")
    _summary(clips, texts, table)
    return 0


def _summary(clips: list[Clip], texts: dict[str, list[str]], table: Path) -> None:
    uniq: dict[str, Clip] = {}
    for c in clips:
        uniq.setdefault(c.sha1, c)
    kinds: dict[str, list[float]] = {}
    for c in uniq.values():
        k = kinds.setdefault(c.kind, [0, 0.0])
        k[0] += 1
        k[1] += c.seconds
    banks = len({c.bank for c in clips})
    print(f"{banks} banks, {len(clips)} clips, {len(uniq)} distinct sounds -> {table.relative_to(config.REPO)}")
    for kind, (n, s) in sorted(kinds.items()):
        print(f"  {kind:<11} {n:5d} distinct  {s / 60:7.1f} min")
    names = {c.name for c in clips if c.bank.startswith("voice/")}
    missing = sorted(v for v in texts if v not in names)
    print(f"  voiced texts naming no clip in any bank: {len(missing)} clip names")
