"""Subtitle rows (S14): voice clips no text carries, and the movies' speech and lyrics.

Ids: `VOX:<clip>` for a voice clip (D-038; the clip name is unique across banks) and
`MOV:<movie>:<nn>` for a movie cue (translation/movie-cues.tsv: start, end, kind; our timing, no
Japanese). Their English lives in translation/<lang>/voice.tsv and movies.tsv. The Japanese is
what Whisper heard (boku4 whisper), written to the local work/voice/ja.tsv by `boku4 voice
--subtitles`, and joined in like the game text: never committed.
"""

from __future__ import annotations

import csv
import json
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from boku4 import config

CUES = config.REPO / "translation" / "movie-cues.tsv"
SOURCE = config.WORK / "voice" / "ja.tsv"
VOX, MOV = "VOX", "MOV"
KINDS = {VOX: "voice", MOV: "movie"}       # Japanese.day value -> translation file voice.tsv / movies.tsv
FILES = {"voice": "voice.tsv", "movie": "movies.tsv"}
NO_SPEECH = 0.6                             # Whisper segments above this are music or noise


def is_sub(i: str) -> bool:
    return i.split(":", 1)[0] in KINDS


@dataclass
class Cue:
    id: str
    start: float
    end: float
    kind: str           # speech | lyric (D-037.1: lyrics are styled apart)


def cues() -> list[Cue]:
    with CUES.open(encoding="utf-8", newline="") as f:
        return [Cue(r["id"], float(r["start"]), float(r["end"]), r["kind"])
                for r in csv.DictReader(f, delimiter="\t")]


def _has_words(text: str) -> bool:
    """At least two letters: a line, a call or a cheer, not a breath or a grunt (D-038)."""
    return sum(unicodedata.category(c)[0] == "L" for c in text) >= 2


def _heard(path: Path) -> dict[str, list[dict]]:
    """wav file name -> Whisper segments (speech only)."""
    out = {}
    if path.is_file():
        for ln in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(ln)
            out[r["file"].split("/")[-1]] = [s for s in r["segments"] if s["no_speech_prob"] < NO_SPEECH]
    return out


def write_source(log=print) -> int:
    """work/voice/ja.tsv: id, kind, seconds, Japanese, for every subtitle id with words."""
    voice = config.WORK / "voice"
    clips = voice / "clips.tsv"
    if not clips.is_file():
        raise config.ConfigError("work/voice/clips.tsv missing: run `boku4 voice` first")
    heard = _heard(voice / "whisper.jsonl")
    timed = _heard(voice / "movies-timed.jsonl")
    rows: list[tuple[str, str, str, str]] = []
    seen = set()
    with clips.open(encoding="utf-8", newline="") as f:
        for c in csv.DictReader(f, delimiter="\t"):
            if c["kind"] not in ("voice-only", "bank-only") or c["name"] in seen:
                continue
            seen.add(c["name"])
            text = " ".join(s["text"] for s in heard.get(c["wav"], []))
            if _has_words(text):
                rows.append((f"{VOX}:{c['name']}", "voice", c["seconds"], text))
    for cue in cues():
        movie = cue.id.split(":")[1]
        segs = timed.get(f"{movie}.wav") or timed.get(f"{movie.split('_')[0]}_1.wav", [])
        text = " ".join(s["text"] for s in segs if abs(s["start"] - cue.start) < 0.05)
        rows.append((cue.id, "movie", f"{cue.end - cue.start:.2f}", text))
    SOURCE.write_text("id\tkind\tseconds\ttext\n" + "".join("\t".join(r) + "\n" for r in rows),
                      encoding="utf-8", newline="\n")
    n_vox = sum(r[1] == "voice" for r in rows)
    log(f"subtitles: {n_vox} voice clips with words, {len(rows) - n_vox} movie cues -> "
        f"{SOURCE.relative_to(config.REPO)}")
    missing = [r[0] for r in rows if r[1] == "movie" and not r[3]]
    if missing:
        log(f"  {len(missing)} cues with no transcript (run `boku4 whisper --timed`?): {', '.join(missing[:5])}")
    return len(rows)


def extend(text: dict, group: dict, members: dict, order: list, day: dict) -> None:
    """Add the local subtitle source to a Japanese table (no-op when it was never written)."""
    if not SOURCE.is_file():
        return
    with SOURCE.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            i = r["id"]
            text[i], group[i] = r["text"], f"sub:{i}"     # each subtitle is its own group
            members[group[i]] = [i]
            order.append(i)
            day[i] = r["kind"]
