"""EBOOT text (S08): the strings the EBOOT itself holds (formats and addresses: research/surfaces.md "EBOOT text").

Ids use the system-text format with the code EBOT, so every system-text path (extract, tl-init, lint,
build) handles them: `EBOT:000:<n>` the save dialog strings (UTF-8, address order), `EBOT:001:<n>` the
19 beetle names (pointer table order), `EBOT:002:000` the glyph Yes/No (u16 cells).
Two kinds of item, both fixed strings that never wrap and never get pages:
  utf8   a NUL-terminated UTF-8 string drawn by the PSP firmware. Notation: the text itself with a `\\n`
         byte written as `{n}`; the full-width space U+3000 and other symbols stay literal; `%d` and
         `%s` stay literal. Budget = bytes from the string's start to the next string's start, minus 1.
         The beetle names are reached only through their pointer table, so they are not written in place:
         the build puts them in our free space and repoints the table (budget MOVED_BUDGET).
  glyph  u16 cells ending in 0x8000, in the usual glyph notation. Budget = its own length in words.
The reader works on the decrypted static EBOOT (work/eboot/base.elf, virtual addresses). The build writes an
armips file with only our bytes, NUL-padded to the full budget (asm/ebtext.asm includes it when it exists).
"""

from __future__ import annotations

import hashlib
import re
import struct
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from boku4 import config

CODE = "EBOT"
ASM = config.REPO / "build" / "ebtext" / "ebtext.asm"
ROW_SAVE, ROW_YESNO = "EBOOT save dialog strings", "EBOOT glyph Yes/No"
ROWS = {ROW_SAVE: (0, 1), ROW_YESNO: (2,)}          # surfaces.tsv row -> the id children it covers

SAVE_FIRST, SAVE_LAST = 0x08AB2378, 0x08AB2938      # the first and last save string starts
NAME_TABLE, NAME_PTRS = 0x08AB2434, 0x08AC0658      # name-entry slots (not text here) and their 200 pointers
BEETLE_PTRS, BEETLE_COUNT = 0x08AA7384, 19          # the only references to the names (checked: S08 part 5)
MOVED_BUDGET = 39   # bytes for a moved string: a sanity cap, not a box width
YESNO = 0x08AC1B68
END = 0x8000
_SPEC = re.compile(r"%%|%[-+ 0#]*\d*(?:\.\d+)?[a-zA-Z]")

Image = tuple[bytes, int, int]                       # (memory, load base, end) as boku4.dis._image


@dataclass(frozen=True)
class Item:
    id: str
    vaddr: int
    kind: str          # "utf8" or "glyph"
    budget: int        # utf8: text bytes (the NUL is extra); glyph: words including the 0x8000
    ptr: int | None = None   # set: the string is moved to free space and this pointer word repointed


def is_ebot(i: str) -> bool:
    return i.startswith(CODE + ":")


def is_utf8(i: str) -> bool:
    """An EBOT id of a UTF-8 string (children 0 and 1); child 2 is glyph cells."""
    return is_ebot(i) and int(i.split(":")[1]) in (0, 1)


def text_id(child: int, item: int) -> str:
    return f"{CODE}:{child:03d}:{item:03d}"


def digest(data: bytes) -> str:
    """Group hash, salted so an EBOOT text never shares a group (and an English row) with any other text."""
    return hashlib.sha1(b"ebot" + data).hexdigest()[:12]


# ---------------------------------------------------------------- reading the image

def _u32(img: Image, addr: int) -> int:
    mem, lo, _ = img
    return struct.unpack_from("<I", mem, addr - lo)[0]


def string_end(img: Image, addr: int) -> int:
    """Address of the NUL that ends the string at `addr`."""
    mem, lo, _ = img
    i = addr - lo
    while mem[i]:
        i += 1
    return i + lo


def budget_at(img: Image, addr: int) -> int:
    """Text bytes available to the string at `addr`: up to the next string's start (the next non-NUL byte
    after its terminator), minus the NUL we must keep."""
    mem, lo, hi = img
    k = string_end(img, addr)
    while k < hi - 1 and mem[k - lo] == 0:
        k += 1
    return k - addr - 1


def _save_starts(img: Image) -> list[int]:
    mem, lo, _ = img
    table_end = max(_u32(img, NAME_PTRS + 4 * k) for k in range(200)) + 4
    out, a = [], SAVE_FIRST
    while a <= SAVE_LAST:
        if NAME_TABLE <= a < table_end:
            a = table_end
        elif mem[a - lo] == 0:
            a += 1
        else:
            e = string_end(img, a)
            if any(b >= 0x80 for b in mem[a - lo:e - lo]):
                out.append(a)
            a = e + 1
    return out


def items(img: Image | None = None) -> list[Item]:
    """Every EBOOT text, in id order."""
    if img is None:
        from boku4 import dis
        img = dis._image()
    out = [Item(text_id(0, n), a, "utf8", budget_at(img, a)) for n, a in enumerate(_save_starts(img))]
    for n in range(BEETLE_COUNT):
        a = _u32(img, BEETLE_PTRS + 4 * n)
        out.append(Item(text_id(1, n), a, "utf8", MOVED_BUDGET, BEETLE_PTRS + 4 * n))
    mem, lo, _ = img
    w, n = YESNO, 0
    while struct.unpack_from("<H", mem, w - lo)[0] != END:
        w, n = w + 2, n + 1
    out.append(Item(text_id(2, 0), YESNO, "glyph", n + 1))
    return out


def image_path() -> Path:
    from boku4 import dis
    return dis.BASE_ELF


_CACHE: dict[str, Item] = {}


def by_id(img: Image | None = None) -> dict[str, Item]:
    """{id: Item}. Without `img` the base ELF is read once per process."""
    if img is not None:
        return {it.id: it for it in items(img)}
    if not _CACHE:
        _CACHE.update((it.id, it) for it in items())
    return _CACHE


def japanese(c, img: Image | None = None) -> list[tuple[str, str, str]]:
    """(id, group hash, notation) for every text. `c` is the glyph codec (for the Yes/No cells)."""
    if img is None:
        from boku4 import dis
        img = dis._image()
    mem, lo, _ = img
    out = []
    for it in items(img):
        if it.kind == "utf8":
            raw = mem[it.vaddr - lo:string_end(img, it.vaddr) - lo]
            out.append((it.id, digest(raw), raw.decode("utf-8").replace("\n", "{n}")))
        else:
            w = list(struct.unpack_from(f"<{it.budget - 1}H", mem, it.vaddr - lo))
            out.append((it.id, digest(struct.pack(f"<{len(w)}H", *w)), c.decode(w)))
    return out


# ---------------------------------------------------------------- checking and building

def specs(s: str) -> list[str]:
    """The printf conversions of a string, in order (the game passes the arguments by position)."""
    return [m for m in _SPEC.findall(s) if m != "%%"]


def utf8(text: str) -> bytes:
    return text.replace("{n}", "\n").encode("utf-8")


def check_row(it: Item, ja_text: str, en_text: str, words: list[int] | None = None) -> list[str]:
    """Problems of an English row for `it`. `words` are the English cells (glyph items only)."""
    out = []
    if "{p:" in en_text or " // " in en_text:
        out.append("page breaks do not exist in EBOOT text")
    if it.kind == "glyph":
        if words is not None:
            if len(words) + 1 > it.budget:
                out.append(f"{len(words) + 1} words with the terminator, budget {it.budget}")
            if END in words or words.count(0x8001) != 1:
                out.append("needs exactly one {n} (the choice is two rows)")
        return out
    n = len(utf8(en_text))
    if n > it.budget:
        out.append(f"{n} bytes in UTF-8, budget {it.budget}")
    if specs(en_text) != specs(ja_text):
        out.append(f"format specifiers {' '.join(specs(en_text)) or 'none'} differ from the Japanese "
                   f"{' '.join(specs(ja_text)) or 'none'} (the game passes the arguments in order)")
    return out


def patches(it_by_id: dict[str, Item], texts: dict[str, str], enc: Callable[[str], list[int]]) -> list[tuple[int, str, bytes]]:
    """[(vaddr, "byte" | "halfword" | "moved", bytes)] for every translated EBOT id, each padded to its full span:
    utf8 -> budget + 1 bytes (text then NULs up to the next string); glyph -> budget words (0x8000 pads);
    an item with `ptr` -> (the pointer word's vaddr, "moved", text + NUL), placed in free space."""
    out = []
    for i, t in texts.items():
        if not is_ebot(i):
            continue
        it = it_by_id[i]
        if it.kind == "utf8":
            b = utf8(t)
            if len(b) > it.budget:
                raise ValueError(f"{i}: {len(b)} bytes, budget {it.budget}")
            if it.ptr is not None:
                out.append((it.ptr, "moved", b + b"\0"))
            else:
                out.append((it.vaddr, "byte", b.ljust(it.budget + 1, b"\0")))
        else:
            w = enc(t)
            if len(w) + 1 > it.budget:
                raise ValueError(f"{i}: {len(w) + 1} words, budget {it.budget}")
            w = (w + [END] * (it.budget - len(w)))
            out.append((it.vaddr, "halfword", struct.pack(f"<{len(w)}H", *w)))
    return sorted(out)


def _bytes(data: bytes) -> list[str]:
    return [".byte " + ",".join(f"0x{x:02X}" for x in data[k:k + 16]) for k in range(0, len(data), 16)]


def asm_text(pats: list[tuple[int, str, bytes]]) -> str:
    """The generated armips file. It starts in free space: the moved strings (labelled), then `ebtext_end`,
    then the in-place writes and the repointed words, each after its `.org`."""
    lines = ["; generated by `boku4 build --lang` (src/boku4/ebtext.py): our EBOOT text bytes only"]
    moved = [(a, d) for a, u, d in pats if u == "moved"]
    for k, (_, data) in enumerate(moved):
        lines.append(f"ebtext_s{k}:")
        lines += _bytes(data)
    lines += [".align 4", "ebtext_end:"]
    for k, (addr, _) in enumerate(moved):
        lines += [f".org 0x{addr:08X}", f".word ebtext_s{k}"]
    for addr, unit, data in pats:
        if unit == "moved":
            continue
        lines.append(f".org 0x{addr:08X}")
        if unit == "byte":
            lines += _bytes(data)
        else:
            for k in range(0, len(data), 16):
                ws = struct.unpack(f"<{len(data[k:k + 16]) // 2}H", data[k:k + 16])
                lines.append(".halfword " + ",".join(f"0x{x:04X}" for x in ws))
    return "\n".join(lines) + "\n"


def write_asm(texts: dict[str, str], enc: Callable[[str], list[int]], path: Path = ASM,
              img: Image | None = None) -> int:
    """Write the generated armips file for the translated EBOT ids in `texts` (none: remove it). Returns the count."""
    path.unlink(missing_ok=True)
    if not any(is_ebot(i) for i in texts):
        return 0
    pats = patches(by_id(img), texts, enc)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(asm_text(pats), encoding="utf-8", newline="\n")
    return len(pats)
