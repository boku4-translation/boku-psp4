"""Map event data: map_gz/M_*.bin.gz, OFS3 slot 1 (see research/event-bytecode.md).

Slot   u32 count, then count x (u32 event id, u32 size, u32 offset in the slot).
Event  u32 k (odd), then k u32 offsets relative to the event start:
         [0], [1]  two small tables read before the script (not decoded yet)
         [2]       bytecode: (u8 opcode, u8 length in u16 words) records, ending in 0x18
         [3..]     (voice, text) pairs; 0 = absent. The voice entry points at a
                   12-byte ASCII clip ID; a text entry at u16 glyph words ending 0x8000.
Scripts reach text by pair index (op 0x11 arg N, or in sequence), never by byte
offset, so a text may move as long as the offset tables follow it.

The writer is a splice: only a text's body words (everything before its first
0x8000) are replaced. Every other byte - code, voice IDs, terminators, padding,
trailing data - is copied. A change in length is rounded up to 4 bytes (all
offsets are 4-aligned) with one zero word after the terminator, and every later
offset in the event and slot tables moves with it. No edits = the same bytes.
"""

from __future__ import annotations

import gzip
import hashlib
import re
import struct
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from boku4 import config
from boku4.containers import Ofs3

SLOT = 1                  # OFS3 child holding the event data
END, NEWLINE, PAGE = 0x8000, 0x8001, 0x8002
OP_END = 0x18
VOICE_LEN = 12
_VOICE_RE = re.compile(rb"([0-9A-Za-z_]+)\x00+")

# Opcode -> record length in u16 words (header included). Fixed per opcode;
# measured over all 4,579 events (research/event-bytecode.md).
OP_WORDS = {
    0x00: 8, 0x02: 3, 0x03: 2, 0x05: 6, 0x06: 3, 0x07: 6, 0x08: 7, 0x09: 7, 0x0A: 6,
    0x0B: 3, 0x0C: 7, 0x0E: 2, 0x0F: 5, 0x10: 5, 0x11: 6, 0x12: 5, 0x13: 4, 0x14: 2,
    0x15: 5, 0x16: 2, 0x17: 5, 0x18: 1, 0x19: 2, 0x1A: 3, 0x1B: 1, 0x1D: 2, 0x1E: 4,
    0x1F: 2, 0x20: 2, 0x23: 4, 0x24: 3, 0x25: 6, 0x27: 6, 0x28: 2, 0x29: 4, 0x2B: 8,
    0x2F: 2, 0x30: 8, 0x31: 8, 0x33: 5, 0x34: 4, 0x36: 4, 0x37: 5, 0x38: 4, 0x3B: 4,
    0x3C: 6, 0x3D: 4, 0x3E: 4,
}


@dataclass
class Text:
    pair: int          # index among the event's (voice, text) pairs = op 0x11's N
    offset: int        # in the event
    words: list[int]   # body: everything before the first 0x8000 (0x8002's parameter included)
    tail: int          # number of 0x8000 words that end it (1, or 2 for most voiced lines)
    voice: str         # ASCII clip ID in the 12 bytes before the text, "" if none
    voice_ptr: bool    # the pair's voice entry is set (some texts carry an ID without it)

    @property
    def digest(self) -> str:
        """Content hash for dedup: the body words only."""
        return hashlib.sha1(struct.pack(f"<{len(self.words)}H", *self.words)).hexdigest()[:12]


@dataclass
class Event:
    index: int         # position in the slot table (event ids repeat inside 242 maps)
    id: int
    offset: int        # in the slot
    raw: bytes
    table: list[int]   # the k sub-table offsets
    texts: list[Text]

    def code(self) -> Iterator[tuple[int, int, bytes]]:
        """(offset, opcode, argument bytes) for each bytecode record, through the 0x18."""
        p = self.table[2]
        while True:
            op = self.raw[p]
            n = self.raw[p + 1]
            if n == 0 or (op in OP_WORDS and OP_WORDS[op] != n):
                raise ValueError(f"event {self.index}: bad record {op:#04x}/{n} at {p:#x}")
            yield p, op, self.raw[p + 2:p + 2 * n]
            p += 2 * n
            if op == OP_END:
                return


OP_CHOICE = 0x24          # u8 preset, u8 0, u8 pair, u8 flag (research/event-bytecode.md, "Choices")


def choices(ev: Event) -> dict[int, tuple[int, int]]:
    """{pair: (preset, flag)} for the texts this event shows as a choice list (op 0x24).
    The preset (EBOOT table 0x08AC1984) fixes the box and the number of options; the text's
    0x8001-separated rows are the prompt rows, then one row per option."""
    out = {}
    for _, op, arg in ev.code():
        if op == OP_CHOICE:
            preset, _, pair, flag = arg[:4]
            out[pair] = (preset, flag)
    return out


OP_SYSCALL = 0x06         # s16 system function (blocking: table 0x08ABFAD0 +4), s16 argument
QUIZ_FN = 0x7D            # the AQ quiz (research/surfaces.md, AQ)
QUIZ_VOICES = ("610000_00", "610000_01", "610000_02")


def quiz_buffers(ev: Event) -> list[int]:
    """Pairs the AQ quiz overwrites in place, for an event that calls it: the choice text gets the
    question and answers, the texts voiced 610000_00..02 the three character lines. The copy has no
    bound, so these texts must be at least as long as the longest AQ item (build pads them)."""
    if not any(op == OP_SYSCALL and struct.unpack_from("<h", a, 0)[0] == QUIZ_FN for _, op, a in ev.code()):
        return []
    return sorted(set(choices(ev)) | {t.pair for t in ev.texts if t.voice in QUIZ_VOICES})


def read_body(raw: bytes, pos: int) -> tuple[list[int], int]:
    """Words from `pos` up to the first 0x8000 (0x8002 takes one parameter); also the 0x8000 run length."""
    words: list[int] = []
    while True:
        w = struct.unpack_from("<H", raw, pos)[0]
        pos += 2
        if w == END:
            break
        words.append(w)
        if w == PAGE:
            words.append(struct.unpack_from("<H", raw, pos)[0])
            pos += 2
    tail = 1
    while pos + 2 <= len(raw) and struct.unpack_from("<H", raw, pos)[0] == END:
        tail += 1
        pos += 2
    return words, tail


def parse_event(index: int, ev_id: int, offset: int, raw: bytes) -> Event:
    k = struct.unpack_from("<I", raw, 0)[0]
    if k < 3 or k % 2 == 0:
        raise ValueError(f"event {index}: sub-table count {k}")
    table = list(struct.unpack_from(f"<{k}I", raw, 4))
    texts = []
    for pair, i in enumerate(range(3, k, 2)):
        t = table[i + 1]
        if not t:
            continue
        words, tail = read_body(raw, t)
        m = _VOICE_RE.fullmatch(raw[t - VOICE_LEN:t]) if t >= VOICE_LEN else None
        texts.append(Text(pair, t, words, tail, m.group(1).decode() if m else "", bool(table[i])))
    return Event(index, ev_id, offset, raw, table, texts)


def parse_slot(slot: bytes) -> list[Event]:
    n = struct.unpack_from("<I", slot, 0)[0]
    out = []
    for i in range(n):
        ev_id, size, off = struct.unpack_from("<III", slot, 4 + 12 * i)
        out.append(parse_event(i, ev_id, off, slot[off:off + size]))
    return out


# ---------------------------------------------------------------- splice writer

def _splice(raw: bytes, edits: list[tuple[int, int, bytes]]):
    """Apply non-overlapping (start, old_end, new) edits; return (bytes, pos map)."""
    edits = sorted(edits)
    out, last, shifts = bytearray(), 0, []
    for s, e, new in edits:
        if s < last:
            raise ValueError("overlapping edits")
        out += raw[last:s] + new
        last = e
        shifts.append((e, len(new) - (e - s)))
    out += raw[last:]

    def new_pos(p: int) -> int:
        return p + sum(d for e, d in shifts if p >= e)

    return bytes(out), new_pos


def rewrite_event(ev: Event, new_words: dict[int, list[int]]) -> bytes:
    """The event with the bodies of some texts replaced ({pair index: words})."""
    by_pair = {t.pair: t for t in ev.texts}
    edits = []
    for pair, words in new_words.items():
        t = by_pair[pair]
        old_len = 2 * (len(t.words) + t.tail)
        new = struct.pack(f"<{len(words)}H", *words) + struct.pack("<H", END) * t.tail
        if (len(new) - old_len) % 4:     # keep 4-alignment
            new += b"\x00\x00"
        edits.append((t.offset, t.offset + old_len, new))
    raw, new_pos = _splice(ev.raw, edits)
    table = [new_pos(x) if x else 0 for x in ev.table]
    return struct.pack(f"<I{len(table)}I", len(table), *table) + raw[4 + 4 * len(table):]


def rewrite_slot(slot: bytes, new_words: dict[tuple[int, int], list[int]]) -> bytes:
    """Slot 1 with text bodies replaced ({(event index, pair index): words})."""
    if not new_words:
        return slot
    events = parse_slot(slot)
    per_event: dict[int, dict[int, list[int]]] = {}
    for (ei, pair), words in new_words.items():
        per_event.setdefault(ei, {})[pair] = words
    new_events = {ei: rewrite_event(events[ei], reps) for ei, reps in per_event.items()}
    edits = [(events[ei].offset, events[ei].offset + len(events[ei].raw), b)
             for ei, b in new_events.items()]
    raw, new_pos = _splice(slot, edits)
    out = bytearray(raw)
    for ev in events:
        start = new_pos(ev.offset)
        size = len(new_events[ev.index]) if ev.index in new_events else len(ev.raw)
        struct.pack_into("<III", out, 4 + 12 * ev.index, ev.id, size, start)
    return bytes(out)


# ---------------------------------------------------------------- maps on disc

@dataclass
class MapText:
    map: str           # "A01000" for M_A01000.bin.gz
    event: Event
    text: Text

    @property
    def id(self) -> str:
        return text_id(self.map, self.event.index, self.text.pair)


def text_id(map_name: str, event: int, pair: int) -> str:
    return f"{map_name}:{event:03d}:{pair:02d}"


def parse_id(text_id: str) -> tuple[str, int, int]:
    m, e, p = text_id.split(":")
    return m, int(e), int(p)


def map_files(disc: Path | None = None) -> list[Path]:
    return sorted(((disc or config.DISC) / "cdimg" / "map_gz").glob("M_*.bin.gz"))


def map_name(p: Path) -> str:
    return p.name.removeprefix("M_").removesuffix(".bin.gz")


def load_slot(p: Path) -> tuple[Ofs3, bytes | None]:
    o = Ofs3(gzip.decompress(p.read_bytes()))
    return o, (o.child(SLOT) if len(o.entries) > SLOT and o.entries[SLOT].size else None)


def map_texts(disc: Path | None = None) -> Iterator[MapText]:
    for p in map_files(disc):
        _, slot = load_slot(p)
        if slot is None:
            continue
        for ev in parse_slot(slot):
            for t in ev.texts:
                yield MapText(map_name(p), ev, t)
