"""`boku4 import`: verify the user's ISO and unpack it into the gitignored disc/.

disc/
  iso/<path>            every ISO9660 file except cdimg0.img (EBOOT, SFO, icons, cdimg.idx)
  cdimg/<path>          every cdimg0.img member, as stored (still compressed)
  manifest.tsv          path, size, sha256 for every file above
  fingerprints.npy      sorted 64-bit fingerprints of 32-byte blocks of all disc
                        data, raw and decompressed; used by `audit --staged`

Re-running import verifies every file against manifest.tsv and only rewrites
what is missing or different.
"""

from __future__ import annotations

import hashlib
import time
from pathlib import Path

from boku4 import containers as C
from boku4 import dfi, iso
from boku4.build import IDX_PATH, IMG_PATH, sha256_file

ISO_SHA256 = "cc44ed954d4e297760ab4890a249d0fde0e8207e145f7e330dce74aecb2b444a"  # UCJS-10095 v1.02


def _leaves(b: bytes):
    """Yield every decompressed layer of a member (for fingerprinting)."""
    yield b
    k = C.kind(b)
    if k == "gzip":
        yield from _leaves(C.parse_gzip(b).data)
    elif k == "gzx":
        yield from _leaves(C.parse_gzx(b).data)
    elif k == "ofs3":
        a = C.Ofs3(b)
        for i, e in enumerate(a.entries):
            child = a.child(i)
            if e.size and C.kind(child) in ("gzip", "gzx", "ofs3"):
                # raw child bytes are already inside `b`; only nested layers add data
                for j, leaf in enumerate(_leaves(child)):
                    if j:
                        yield leaf


def run(src_iso: Path, disc: Path, verify_iso: bool = True, log=print, fingerprints: bool = True) -> int:
    """`fingerprints`: also index every block for `audit --staged` (the patcher skips it)."""
    t0 = time.monotonic()
    if verify_iso:
        digest = sha256_file(src_iso)
        if digest != ISO_SHA256:
            log(f"import: {src_iso.name} has SHA-256 {digest}, expected UCJS-10095 v1.02 ({ISO_SHA256})")
            return 1
        log("import: ISO SHA-256 OK (UCJS-10095 v1.02)")

    manifest_path = disc / "manifest.tsv"
    known: dict[str, tuple[int, str]] = {}
    if manifest_path.is_file():
        for line in manifest_path.read_text(encoding="utf-8").splitlines():
            p, size, h = line.split("\t")
            known[p] = (int(size), h)

    rows: list[str] = []
    written = verified = 0
    from boku4.audit import Fingerprinter
    fp = Fingerprinter()

    def store(rel: str, data: bytes) -> None:
        nonlocal written, verified
        h = hashlib.sha256(data).hexdigest()
        target = disc / rel
        if rel in known and known[rel] == (len(data), h) and target.is_file() \
                and target.stat().st_size == len(data) and hashlib.sha256(target.read_bytes()).hexdigest() == h:
            verified += 1
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            written += 1
        rows.append(f"{rel}\t{len(data)}\t{h}")

    with iso.IsoImage.open(src_iso) as image:
        for e in image.files():
            if e.path == IMG_PATH:
                continue
            data = image.read_file(e)
            store(f"iso/{e.path}", data)
            if fingerprints:
                fp.add(data)
        index = dfi.DfiIndex(image.read_file(image.find(IDX_PATH)))
        base = image.find(IMG_PATH).lba * iso.SECTOR
        for f in index.files:
            data = dfi.read_member(image.f, f, base) if f.size else b""
            store(f"cdimg/{f.path}", data)
            for leaf in _leaves(data) if fingerprints else ():
                fp.add(leaf)

    disc.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    n = fp.save(disc / "fingerprints.npy") if fingerprints else 0
    log(f"import: {len(rows)} files ({written} written, {verified} verified), "
        f"{n} fingerprints, {time.monotonic() - t0:.0f}s")
    return 0
