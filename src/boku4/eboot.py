"""EBOOT pipeline: decrypt, static base with free space, armips, patch records.

    original EBOOT.BIN (encrypted ~PSP)
      -> pspdecrypt (separate GPL program)        -> decrypted PRX
      -> prx.to_static(MAIN_BASE, FREE_SIZE)      -> base ELF (relocated, + free space)
      -> armips asm/main.asm                      -> patched ELF (dev only)
      -> make_record(base, patched)               -> patch record: our code bytes + copy ops
      -> apply_record(base, record)               -> our code in the EBOOT
      -> tldata.apply(..., record tl_area)        -> + the translation data: the EBOOT.BIN in the ISO

The record never holds original bytes: words the patch leaves alone are not in it,
and original instructions our code re-runs (displaced by a hook) are "copy" ops
that the patcher fills from the user's own base. See research/eboot.md. The record holds no
translation data (docs/payload-format.md): the patcher applies it with `from_record` and no armips.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from boku4 import config, prx

EBOOT_PATH = "PSP_GAME/SYSDIR/EBOOT.BIN"
DECRYPTED_SHA256 = "e799dfc22eabb9aa5d66ad76a161bb398e7cd95738496af1baecac8735264275"
FREE_SIZE = 0x40000  # our code and data, after the original bss (research/eboot.md); 256 KB since S14 (the movie subtitles' pixels)
RECORD_FORMAT = "boku4-eboot-patch/2"     # /2 (S15): code only, plus the translation area tl_area..tl_end
_COPY = re.compile(r"COPYORIG ([0-9A-F]{8}) ([0-9A-F]{8}) ([0-9A-F]{4})")
_TL_AREA = re.compile(r"TL_AREA ([0-9A-F]{8})")


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def decrypt(encrypted: bytes, pspdecrypt: Path, workdir: Path) -> bytes:
    """Decrypt the original EBOOT with pspdecrypt (run as a separate program)."""
    workdir.mkdir(parents=True, exist_ok=True)
    enc, dec = workdir / "EBOOT.enc", workdir / "EBOOT.dec.elf"
    if dec.exists() and sha256(dec.read_bytes()) == DECRYPTED_SHA256:
        return dec.read_bytes()
    enc.write_bytes(encrypted)
    r = subprocess.run([str(pspdecrypt), str(enc), "-o", str(dec)], capture_output=True, text=True)
    enc.unlink()
    if r.returncode != 0 or not dec.exists():
        raise RuntimeError(f"pspdecrypt failed ({r.returncode}): {r.stdout}{r.stderr}".strip())
    data = dec.read_bytes()
    if sha256(data) != DECRYPTED_SHA256:
        raise RuntimeError("decrypted EBOOT has an unexpected hash (wrong disc version?)")
    return data


@dataclass(frozen=True)
class Layout:
    """Where things are in the base ELF. One offset maps every segment."""

    headersize: int  # vaddr - file offset, the same for every PT_LOAD
    free_start: int  # first vaddr of our free space
    free_end: int    # one past the last

    def off(self, vaddr: int) -> int:
        return vaddr - self.headersize


def make_base(decrypted: bytes) -> tuple[bytes, Layout]:
    p = prx.Prx.parse(decrypted)
    base = p.to_static(prx.MAIN_BASE, FREE_SIZE)
    b = prx.Prx.parse(base)
    deltas = {s.vaddr - s.offset for s in b.loads}
    if len(deltas) != 1:
        raise ValueError(f"segments disagree on the vaddr-offset delta: {sorted(map(hex, deltas))}")
    last_orig = p.loads[-1]
    free_start = prx.MAIN_BASE + -(-(last_orig.vaddr + last_orig.memsz) // 16) * 16
    last = b.loads[-1]
    return base, Layout(deltas.pop(), free_start, last.vaddr + last.memsz)


@dataclass(frozen=True)
class Copy:
    at: int    # vaddr in the patched image
    src: int   # vaddr in the base image
    size: int


def assemble(armips: Path, main_asm: Path, base_path: Path, out_path: Path, layout: Layout,
             cwd: Path) -> tuple[list[Copy], int]:
    """Run armips on `main_asm` against `base_path`; returns the copy-from-original ranges and the
    translation area's start (`tl_area`)."""
    cmd = [str(armips), str(main_asm),
           "-strequ", "BASE_ELF", base_path.as_posix(), "-strequ", "OUT_ELF", out_path.as_posix(),
           "-definelabel", "HEADERSIZE", hex(layout.headersize),
           "-definelabel", "FREE_START", hex(layout.free_start),
           "-definelabel", "FREE_END", hex(layout.free_end),
           "-sym", (config.BUILD / "eboot.sym").as_posix()]     # our labels, for breakpoints (dev)
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"armips failed:\n{r.stdout}{r.stderr}")
    area = _TL_AREA.search(r.stdout)
    if area is None:
        raise RuntimeError("armips gave no TL_AREA notice (asm/main.asm)")
    return [Copy(int(a, 16), int(s, 16), int(n, 16)) for a, s, n in _COPY.findall(r.stdout)], int(area.group(1), 16)


def make_record(base: bytes, patched: bytes, copies: list[Copy], layout: Layout, tl_area: int) -> dict:
    """Patch record: the words that differ from the base, minus the copy ranges."""
    if len(base) != len(patched):
        raise ValueError("armips changed the file size; grow FREE_SIZE instead")
    covered = set()
    for c in copies:
        if patched[layout.off(c.at):layout.off(c.at) + c.size] != base[layout.off(c.src):layout.off(c.src) + c.size]:
            raise ValueError(f"copy at {c.at:#x} does not match the base at {c.src:#x}")
        covered.update(range(layout.off(c.at), layout.off(c.at) + c.size, 4))
    ops: list[dict] = []
    run_start = None
    for off in range(0, len(base) + 4, 4):
        changed = off < len(base) and off not in covered and base[off:off + 4] != patched[off:off + 4]
        if changed and run_start is None:
            run_start = off
        elif not changed and run_start is not None:
            ops.append({"at": f"{run_start + layout.headersize:08x}",
                        "data": patched[run_start:off].hex()})
            run_start = None
    ops += [{"at": f"{c.at:08x}", "copy_from": f"{c.src:08x}", "size": c.size} for c in copies]
    ops.sort(key=lambda o: o["at"])
    return {"format": RECORD_FORMAT, "decrypted_sha256": DECRYPTED_SHA256,
            "load_base": f"{prx.MAIN_BASE:08x}", "free_size": FREE_SIZE,
            "headersize": f"{layout.headersize:08x}",
            "tl_area": f"{tl_area:08x}", "tl_end": f"{layout.free_end:08x}",
            "ops": ops, "result_sha256": sha256(patched)}


def apply_record(base: bytes, record: dict) -> bytes:
    if record.get("format") != RECORD_FORMAT:
        raise ValueError(f"unknown record format {record.get('format')}")
    hs = int(record["headersize"], 16)
    out = bytearray(base)
    for op in record["ops"]:
        at = int(op["at"], 16) - hs
        if "copy_from" in op:
            src = int(op["copy_from"], 16) - hs
            out[at:at + op["size"]] = base[src:src + op["size"]]
        else:
            data = bytes.fromhex(op["data"])
            out[at:at + len(data)] = data
    if sha256(out) != record["result_sha256"]:
        raise ValueError("patched EBOOT hash mismatch")
    return bytes(out)


def apply_tl(code: bytes, record: dict, data) -> bytes:
    """The code-patched EBOOT with the translation data (boku4.tldata.TlData or None) written in."""
    from boku4 import tldata

    if data is None:
        return code
    return tldata.apply(code, int(record["headersize"], 16), int(record["tl_area"], 16),
                        int(record["tl_end"], 16), data)


def from_record(encrypted: bytes, pspdecrypt: Path, record: dict, workdir: Path) -> tuple[bytes, bytes]:
    """The patcher's path (no armips): (static base, code-patched EBOOT) from the user's EBOOT and a record."""
    base, _ = make_base(decrypt(encrypted, pspdecrypt, workdir))
    return base, apply_record(base, record)


def build(encrypted: bytes, tools: dict[str, Path], repo: Path, workdir: Path,
          record_out: Path, log=print) -> tuple[bytes, bytes, dict]:
    """Full dev pipeline. Returns (static base, code-patched EBOOT applied from the record, record)."""
    dec = decrypt(encrypted, tools["pspdecrypt"], workdir)
    base, layout = make_base(dec)
    base_path, out_path = workdir / "base.elf", workdir / "patched.elf"
    base_path.write_bytes(base)
    copies, tl_area = assemble(tools["armips"], repo / "asm" / "main.asm", base_path.resolve(),
                               out_path.resolve(), layout, repo)
    patched = out_path.read_bytes()
    record = make_record(base, patched, copies, layout, tl_area)
    record_out.parent.mkdir(parents=True, exist_ok=True)
    record_out.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    ours = sum(len(o["data"]) // 2 for o in record["ops"] if "data" in o)
    log(f"eboot: {len(record['ops'])} ops ({ours} bytes ours, {sum(c.size for c in copies)} "
        f"copied from the original), free space {layout.free_start:#x}-{layout.free_end:#x}, "
        f"translation area from {tl_area:#x} ({layout.free_end - tl_area} bytes)")
    return base, apply_record(base, record), record
