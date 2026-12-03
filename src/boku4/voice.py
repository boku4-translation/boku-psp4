"""Voice and sound decode (S14): every SGXD bank under cdimg/sound and the movies' audio -> work/voice/.

vgmstream runs as a separate program. Each distinct clip (by PCM hash) is written once
to work/voice/wav/<name>.wav; work/voice/clips.tsv lists every clip of every bank with
its hash, wav file and how the game text uses it. Everything here is game audio or
derived from it: work/ only, never committed.
"""

from __future__ import annotations

import csv
import hashlib
import os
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


def pmf_audio(pmf: bytes) -> bytes:
    """A PMF's audio track as an OMA file vgmstream reads (research/surfaces.md "Movies").

    The ATRAC3+ track is MPEG private stream 1, substream 0: each packet's payload starts
    with a 4-byte substream header, then frames of an 8-byte header (0F D0, 2-byte codec
    params, 4 zero bytes) and the frame data. OMA wants the bare frames after its header.
    """
    stream = bytearray()
    i = 0x800  # the PSMF header
    while (i := pmf.find(b"\x00\x00\x01\xbd", i)) >= 0:
        length = int.from_bytes(pmf[i + 4:i + 6], "big")
        p = pmf[i + 9 + pmf[i + 8]:i + 6 + length]
        if p[:1] == b"\x00":
            stream += p[4:]
        i += 6 + length
    j = stream.find(b"\x0f\xd0")
    if j < 0:
        raise ValueError("no ATRAC3+ frames in the PMF")
    params = int.from_bytes(stream[j + 2:j + 4], "big")
    size = ((params & 0x3FF) + 1) * 8
    frames = bytearray()
    while j + 8 + size <= len(stream):
        if stream[j:j + 2] != b"\x0f\xd0":
            raise ValueError(f"lost ATRAC3+ frame sync at {j}")
        frames += stream[j + 8:j + 8 + size]
        j += 8 + size
    ea3 = bytearray(96)
    ea3[0:4] = b"EA3\x01"
    ea3[4:8] = b"\x00\x60\xff\xff"  # header size 96, not encrypted
    ea3[32] = 1  # ATRAC3+
    ea3[33:36] = params.to_bytes(3, "big")
    return b"ea3\x03" + bytes(6) + bytes(ea3) + bytes(frames)


def _decode_movie(vgm: Path, pmf: Path, tmp: Path) -> list[Clip]:
    oma = tmp / f"{pmf.stem}.oma"
    oma.write_bytes(pmf_audio(pmf.read_bytes()))
    clips = _decode_bank(vgm, oma, tmp, rel=f"movie/{pmf.name}")
    for c in clips:
        c.name = pmf.stem
    return clips


def _decode_bank(vgm: Path, bank: Path, tmp: Path, rel: str | None = None) -> list[Clip]:
    """Decode every subsong of one bank into tmp/<n>__<name>.wav and read them back."""
    rel = rel or bank.relative_to(SOUND).as_posix()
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
        return top  # bgm, aq, se, movie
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
    movies = sorted(m for m in (config.DISC / "cdimg" / "movie").glob("*.pmf")
                    if not only or only in f"movie/{m.name}")
    if not banks and not movies:
        print("boku4 voice: no banks under disc/cdimg/sound (run `boku4 import`)", file=sys.stderr)
        return 1
    texts = _texts_by_voice()
    wavdir = OUT / "wav"
    wavdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="boku4-voice-") as t:
        tmp = Path(t)
        with ThreadPoolExecutor(jobs) as ex:
            clips = [c for cs in ex.map(lambda b: _decode_bank(vgm, b, tmp), banks) for c in cs]
            clips += [c for cs in ex.map(lambda m: _decode_movie(vgm, m, tmp), movies) for c in cs]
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


def whisper(kinds: list[str], limit: int | None = None, timed: bool = False) -> int:
    """Transcribe the distinct sounds of the given kinds with tools/whisper (its own env, a
    subprocess) into work/voice/whisper.jsonl. Resumable: files already there are skipped."""
    table = OUT / "clips.tsv"
    if not table.is_file():
        raise config.ConfigError("work/voice/clips.tsv missing: run `boku4 voice` first")
    models = config.path("tools", "whisper_models")
    wavs: dict[str, None] = {}
    with table.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row["kind"] in kinds:
                wavs.setdefault((OUT / "wav" / row["wav"]).relative_to(config.REPO).as_posix())
    files = list(wavs)[:limit] if limit else list(wavs)
    if not files:
        print(f"boku4 whisper: no sounds of kind {', '.join(kinds)}", file=sys.stderr)
        return 1
    lst = OUT / "whisper-todo.txt"
    lst.write_text("\n".join(files) + "\n", encoding="utf-8")
    cmd = ["uv", "run", "--project", "tools/whisper", "python", "tools/whisper/transcribe.py",
           "--models", str(models), "--out", str(OUT / ("movies-timed.jsonl" if timed else "whisper.jsonl")), "--list", str(lst)]
    if timed:
        cmd.append("--timed")
    env = {**os.environ, "HF_HUB_DISABLE_SYMLINKS_WARNING": "1"}
    return subprocess.run(cmd, cwd=config.REPO, env=env).returncode
