"""`boku4 payload` and `boku4 audit payload` (S15): what the patcher ships besides its code.

Layout and rules: docs/payload-format.md. Only our work goes in: our translation (ids and English), the
glyph table (D-006), our font, our texture specs and drawings, the OFL overlay fonts, and the EBOOT code
record (our bytes plus copy-from-original ops). The audit decodes everything that could hide game data
(the record's byte ops, our PNGs' pixels) and checks it against the disc-match index of `boku4 import`.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from boku4 import __version__, audit, config

FORMAT = "boku4-payload/1"
OUT = config.BUILD / "payload"
RECORD = "eboot.patch.json"
COMMON = ["LICENSE", "LICENSE-CC-BY-SA-4.0",
          "translation/layout.toml", "translation/movie-cues.tsv", "translation/glyphs.tsv",
          "font/latin.txt", "font/compose.tsv", "font/charmap.tsv", "font/twins.tsv"]


def shipped(rel: str, data: bytes) -> bytes:
    """A file as the payload ships it: a translation TSV without its `#` comment lines (translator notes
    quote the Japanese in romaji, and the build never reads them; Opus-REV S15)."""
    if rel.startswith("translation/") and rel.count("/") == 2 and rel.endswith(".tsv"):
        lines = data.decode("utf-8").split("\n")
        return "\n".join(ln for ln in lines if not ln.startswith("#")).encode("utf-8")
    return data


def files(langs: list[str], root: Path = config.REPO) -> list[str]:
    """Repo-relative paths of the payload's files (besides the manifest and the record)."""
    out = list(COMMON)
    out += sorted(p.relative_to(root).as_posix() for p in (root / "font" / "overlay").iterdir() if p.is_file())
    for lang in langs:
        out += sorted(p.relative_to(root).as_posix() for p in (root / "translation" / lang).glob("*.tsv"))
        out += sorted(p.relative_to(root).as_posix() for p in (root / "textures" / lang).rglob("*") if p.is_file())
    return out


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def code_record(log=print) -> dict:
    """Assemble the EBOOT code record from the imported disc (armips; dev only)."""
    from boku4 import eboot, latinfont

    latinfont.run(do_inject=False, regen_charmap=False)      # build/font/widths.bin, twins.bin for asm/vwf.asm
    tools = {"pspdecrypt": config.path("tools", "pspdecrypt"), "armips": config.path("tools", "armips")}
    enc = (config.DISC / "iso" / eboot.EBOOT_PATH).read_bytes()
    _, _, record = eboot.build(enc, tools, config.REPO, config.WORK / "eboot", config.BUILD / RECORD, log)
    return record


def write(out: Path = OUT, langs: list[str] | None = None, log=print) -> Path:
    """Write the payload folder `out` from the repo; returns the manifest's path."""
    import shutil

    from boku4 import eboot, importer

    langs = langs or ["en"]
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    listed: dict[str, str] = {}
    for rel in files(langs):
        data = shipped(rel, (config.REPO / rel).read_bytes())
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_bytes(data)
        listed[rel] = _sha(data)
    rec = json.dumps(code_record(log), indent=1).encode() + b"\n"
    (out / RECORD).write_bytes(rec)
    listed[RECORD] = _sha(rec)
    manifest = {"format": FORMAT, "version": __version__, "iso_sha256": importer.ISO_SHA256,
                "eboot_decrypted_sha256": eboot.DECRYPTED_SHA256, "langs": langs, "files": listed}
    path = out / "manifest.json"
    path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    size = sum((out / r).stat().st_size for r in listed)
    log(f"payload: {len(listed)} files, {size // 1024} KB -> {out}")
    return path


def blobs(out: Path, manifest: dict):
    """(name, bytes) of everything the disc-match check must see: each file as stored, the record's
    byte ops decoded, and each PNG's raw RGBA pixels."""
    for rel in manifest["files"]:
        data = (out / rel).read_bytes()
        yield rel, data
        if rel == RECORD:
            for op in json.loads(data)["ops"]:
                if "data" in op:
                    yield f"{rel} op at {op['at']}", bytes.fromhex(op["data"])
        elif rel.endswith(".png"):
            from PIL import Image

            with Image.open(out / rel) as im:
                yield f"{rel} pixels", im.convert("RGBA").tobytes()


def content_match(data: bytes, index) -> tuple[int | None, int]:
    """(offset of the first 32-byte window matching the disc that has content, number of matches
    ignored as flat). A window of at most two distinct 4-byte values (a flat colour, or one pixel of
    an edge against it: S15, the owner's hand-drawn calendar layer) carries nothing of the game's."""
    import numpy as np

    if len(data) < 32 or len(index) == 0:
        return None, 0
    fps, offs = audit.window_fingerprints(data)
    pos = np.searchsorted(index, fps)
    pos[pos >= len(index)] = len(index) - 1
    flat = 0
    for off in sorted(int(o) for o in offs[np.asarray(index)[pos] == fps]):
        if len({data[off + k:off + k + 4] for k in range(0, 32, 4)}) <= 2:
            flat += 1
            continue
        return off, flat
    return None, flat


SHORT_OP_MIN = 8          # shorter ops are one or two instructions: too short to carry the game's content
SIGNOFF = "textures/signoff.txt"


def short_op_match(data: bytes, elfs: list[bytes]) -> bool:
    """An op of SHORT_OP_MIN to 31 bytes (below the 32-byte window) found verbatim in the original ELF:
    it should be a copy-from-original op (D-046.5). Ops whose bytes are all under 0x20 (a table of small
    numbers: not text, which starts at 0x20 in ASCII and Shift-JIS, and not real code) are not content."""
    if not SHORT_OP_MIN <= len(data) < 32:
        return False
    if max(data) < 0x20:
        return False
    return any(data in e for e in elfs)


def load_signoff(path: Path) -> set[tuple[str, str]]:
    """textures/signoff.txt: `<sha256> <payload path> <who> <date>`, one line per PNG a human has looked at
    and signed as our own drawing (D-046.5). Re-encoded game art would not match the disc index, so the
    disc check alone cannot clear a PNG."""
    out = set()
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                digest, name = line.split()[:2]
                out.add((name, digest))
    return out


def check(out: Path = OUT) -> list[audit.Finding]:
    """The payload audit: manifest hashes, no file outside it, the usual blob rules (binary allowlist,
    no CJK outside the allowlist), and no 64-byte run matching the disc in any decoded blob."""
    found: list[audit.Finding] = []
    mpath = out / "manifest.json"
    if not mpath.is_file():
        return [audit.Finding(str(out), "REJECT", "no manifest.json: run `boku4 payload` first")]
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    on_disk = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()} - {"manifest.json"}
    for rel in sorted(on_disk - set(manifest["files"])):
        found.append(audit.Finding(rel, "REJECT", "file not listed in the manifest"))
    for rel, digest in manifest["files"].items():
        if rel not in on_disk:
            found.append(audit.Finding(rel, "REJECT", "listed in the manifest but missing"))
        elif _sha((out / rel).read_bytes()) != digest:
            found.append(audit.Finding(rel, "REJECT", "hash differs from the manifest"))
    bin_allow = audit.load_patterns(config.REPO / "audit-allow.txt") + [RECORD]
    cjk_allow = audit.load_patterns(config.REPO / "audit-cjk-allow.txt")
    exempt = audit.load_disc_exempt(config.REPO / "audit-disc-allow.txt")
    for rel in manifest["files"]:
        if rel in on_disk:
            found += [f for f in audit.check_blob(rel, (out / rel).read_bytes(), bin_allow, cjk_allow)
                      if "1 MB" not in f.msg]       # the payload has no per-file size cap
    signed = load_signoff(config.REPO / SIGNOFF)
    for rel in manifest["files"]:
        if rel.endswith(".png") and rel in on_disk and (rel, _sha((out / rel).read_bytes())) not in signed:
            found.append(audit.Finding(rel, "REJECT", f"PNG not signed off in {SIGNOFF} (or changed since)"))
    fp =config.DISC / "fingerprints.npy"
    if not fp.is_file():
        found.append(audit.Finding("disc/", "REJECT", "no disc-match index: run `boku4 import` first"))
        return found
    index = audit.load_fingerprints(fp)
    # The disc's EBOOT is encrypted, so the disc index never holds its code: check the record against
    # the decrypted EBOOT and the static base too (made by any EBOOT build, in work/eboot/).
    import numpy as np

    elfs = [config.WORK / "eboot" / n for n in ("EBOOT.dec.elf", "base.elf")]
    if not all(p.is_file() for p in elfs):
        found.append(audit.Finding("work/eboot/", "REJECT", "no decrypted EBOOT: run `boku4 payload` (or a build)"))
        return found
    elf_bytes = [p.read_bytes() for p in elfs]
    eboot_index = np.unique(np.concatenate([audit.block_fingerprints(b) for b in elf_bytes]))
    for op in json.loads((out / RECORD).read_bytes())["ops"] if RECORD in on_disk else []:
        if "data" in op and short_op_match(bytes.fromhex(op["data"]), elf_bytes):
            found.append(audit.Finding(f"{RECORD} op at {op['at']}", "REJECT",
                                       "short op matches the original EBOOT: make it a copy op"))
    flat = 0
    for name, data in blobs(out, manifest):
        rel = name.split(" ")[0]
        if audit.disc_exempt(rel, (out / rel).read_bytes(), exempt):
            continue
        hit, n = content_match(data, index)
        if hit is None and rel == RECORD:
            hit, n2 = content_match(data, eboot_index)
            n += n2
        flat += n
        if hit is not None:
            found.append(audit.Finding(name, "REJECT", f"bytes at offset {hit} match original disc data"))
    if flat:
        found.append(audit.Finding("payload", "INFO", f"{flat} disc matches ignored as flat (<= 2 distinct pixels)"))
    return found


def run_check(out: Path = OUT, log=print) -> int:
    found = check(out)
    for f in found:
        log(f"audit payload {f.level}: {f.path}: {f.msg}")
    rejects = sum(f.level == "REJECT" for f in found)
    log(f"audit payload: {'clean' if not rejects else f'{rejects} rejection(s)'} ({out})")
    return 1 if rejects else 0
