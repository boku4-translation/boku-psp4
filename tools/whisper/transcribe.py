"""Transcribe audio files with faster-whisper (S14). Runs only in this folder's own env:

    uv run --project tools/whisper python tools/whisper/transcribe.py --models DIR --out OUT.jsonl FILE...
    ... --list FILES.txt   (one path per line, instead of FILE...)

One JSON line per file: {"file", "seconds", "language", "segments": [{"start", "end", "text",
"avg_logprob", "no_speech_prob"}]}. A file already in OUT is skipped, so a stopped run resumes.
The output is game speech: keep it in work/, never commit it.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path


def _cuda_dlls() -> None:
    """Windows: make the cuBLAS/cuDNN DLLs from the nvidia-* wheels findable by CTranslate2."""
    if sys.platform != "win32":
        return
    import importlib.util

    spec = importlib.util.find_spec("nvidia")
    if not spec or not spec.submodule_search_locations:
        return
    for root in spec.submodule_search_locations:
        for b in Path(root).glob("*/bin"):
            os.add_dll_directory(str(b))
            os.environ["PATH"] = f"{b}{os.pathsep}{os.environ['PATH']}"


def _load_wav(path: str):
    """16-bit PCM WAV -> mono float32 at 16 kHz (what Whisper takes), without PyAV."""
    import wave
    from math import gcd

    import numpy as np
    from scipy.signal import resample_poly

    with wave.open(path, "rb") as f:
        rate, ch, width = f.getframerate(), f.getnchannels(), f.getsampwidth()
        raw = f.readframes(f.getnframes())
    if width != 2:
        raise ValueError(f"{path}: {8 * width}-bit WAV, expected 16-bit PCM")
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    g = gcd(rate, 16000)
    return resample_poly(x, 16000 // g, rate // g).astype(np.float32)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("files", nargs="*")
    p.add_argument("--list", help="text file with one audio path per line")
    p.add_argument("--out", required=True)
    p.add_argument("--models", required=True, help="model download folder (outside the repo)")
    p.add_argument("--model", default="large-v3")
    p.add_argument("--language", default="ja")
    p.add_argument("--device", default="cuda")
    p.add_argument("--compute-type", default="float16")
    p.add_argument("--beam-size", type=int, default=5)
    p.add_argument("--check", action="store_true", help="only load the model on the device and exit")
    p.add_argument("--timed", action="store_true", help="subtitle timing: word timestamps in each segment")
    p.add_argument("--vad", action="store_true",
                   help="voice-activity filter (tighter speech times, but it drops sung lyrics)")
    a = p.parse_args()

    _cuda_dlls()
    from faster_whisper import WhisperModel

    t0 = time.time()
    model = WhisperModel(a.model, device=a.device, compute_type=a.compute_type, download_root=a.models)
    print(f"model {a.model} on {a.device}/{a.compute_type} loaded in {time.time() - t0:.1f} s", file=sys.stderr)
    if a.check:
        return 0

    files = list(a.files)
    if a.list:
        files += [ln.strip() for ln in Path(a.list).read_text(encoding="utf-8").splitlines() if ln.strip()]
    out = Path(a.out)
    done = set()
    if out.is_file():
        done = {json.loads(ln)["file"] for ln in out.read_text(encoding="utf-8").splitlines() if ln.strip()}
    todo = [f for f in files if f not in done]
    print(f"{len(todo)} to do ({len(files) - len(todo)} already in {out})", file=sys.stderr)
    t0 = time.time()
    with out.open("a", encoding="utf-8", newline="\n") as fh:
        for i, f in enumerate(todo, 1):
            segs, info = model.transcribe(_load_wav(f), language=a.language, beam_size=a.beam_size,
                                          vad_filter=a.vad, word_timestamps=a.timed,
                                          condition_on_previous_text=False)
            rec = {"file": f, "seconds": round(info.duration, 3), "language": info.language, "segments": []}
            for s in segs:
                seg = {"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(),
                       "avg_logprob": round(s.avg_logprob, 3), "no_speech_prob": round(s.no_speech_prob, 3)}
                if a.timed and s.words:
                    seg["words"] = [[round(w.start, 2), round(w.end, 2), w.word] for w in s.words]
                rec["segments"].append(seg)
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
            if i % 50 == 0 or i == len(todo):
                print(f"  {i}/{len(todo)}  {time.time() - t0:.0f} s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
