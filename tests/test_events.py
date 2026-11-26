"""Map event layout, the text splice writer and the text notation (no disc needed).
The disc-wide gates are `boku4 extract --check` and `smoke` (research/event-bytecode.md)."""

import struct

from boku4 import events
from boku4.textcodec import Codec


def _event(texts: list[tuple[bytes, list[int], int]], code: bytes | None = None) -> bytes:
    """k = 3 + 2n; tables [0], [1]; code (default: 0x11 show text 0, 0x18 end; 4-aligned); then
    (voice, text) pairs."""
    k = 3 + 2 * len(texts)
    head = 4 + 4 * k
    body = bytearray(b"\x01\x00\x00\x00" * 2)                       # tables [0], [1]
    code = code or bytes([0x11, 6]) + struct.pack("<IIH", 0, 0, 1) + bytes([0x18, 1]) + b"\x00\x00"
    offs = [head, head + 4, head + 8]
    body += code
    for voice, words, tail in texts:
        body += voice.ljust(12, b"\x00") if voice else b""
        offs += [head + len(body) - 12 if voice else 0, head + len(body)]
        body += struct.pack(f"<{len(words)}H", *words) + struct.pack("<H", 0x8000) * tail
        body += b"\x00" * (-len(body) % 4)
    return struct.pack(f"<I{k}I", k, *offs) + bytes(body)


def _slot(evs: list[bytes]) -> bytes:
    out, off = bytearray(struct.pack("<I", len(evs))), 4 + 12 * len(evs)
    for i, e in enumerate(evs):
        out += struct.pack("<III", 0x100 + i, len(e), off)
        off += len(e)
    return bytes(out) + b"".join(evs)


def test_quiz_buffers_are_the_choice_and_the_610000_texts_of_events_calling_the_quiz():
    # Catches (S08 part 11): the AQ quiz copies its items into these texts with no bound, so a buffer
    # missed here stays at its Japanese length and an English item overruns the next text.
    syscall = lambda fn: bytes([0x06, 3]) + struct.pack("<hh", fn, 0)
    choice = bytes([0x24, 3, 17, 0, 1, 0])                           # preset 17, pair 1
    texts = [(b"003500_00", [1], 2), (b"", [2], 1), (b"610000_01", [3], 2), (b"003500_01", [4], 2)]
    quiz = _event(texts, syscall(0x7D) + choice + bytes([0x18, 1, 0, 0]))
    other = _event(texts, syscall(0x7E) + choice + bytes([0x18, 1, 0, 0]))
    a, b = events.parse_slot(_slot([quiz, other]))
    assert events.quiz_buffers(a) == [1, 2] and events.quiz_buffers(b) == []


def test_splice_moves_later_texts_and_events_but_keeps_code_voice_and_terminators():
    # Catches: a grown text that overwrites the next text's voice ID, an odd growth that
    # breaks 4-alignment, a stale event size/offset in the slot table, and a no-op edit
    # that changes bytes (the null round-trip gate).
    a = _event([(b"013000_18", [0x75, 0x8002, 129, 0x76], 2), (b"013000_19", [0x77, 0x8001, 0], 2)])
    b = _event([(b"", [0x78, 0x79], 1)])
    slot = _slot([a, b])
    orig = events.parse_slot(slot)
    assert events.rewrite_slot(slot, {(0, 0): orig[0].texts[0].words}) == slot

    grown = orig[0].texts[0].words + [0x7A, 0x7B, 0x7C]              # +3 words: needs padding
    new = events.rewrite_slot(slot, {(0, 0): grown})
    back = events.parse_slot(new)
    assert [(t.words, t.voice, t.tail) for t in back[0].texts] == [
        (grown, "013000_18", 2), ([0x77, 0x8001, 0], "013000_19", 2)]
    assert list(back[0].code()) == list(orig[0].code())
    assert all(x % 4 == 0 for x in back[0].table) and back[1].offset % 4 == 0
    assert back[1].offset == back[0].offset + len(back[0].raw) and back[1].raw == b


def test_notation_is_lossless_for_duplicates_controls_and_unlabeled_cells():
    # Catches: a higher duplicate cell (horizontal punctuation, second small-kana set)
    # decoding to the same character as the lower one and re-encoding to the wrong cell,
    # and a page-break parameter or unknown control word being dropped.
    c = Codec({0x001: (chr(0x3001), "sure"), 0x5D8: (chr(0x3001), "sure"),
               0x075: (chr(0x3042), "sure"), 0x00A: (chr(0x3043), "unsure")})
    words = [0x075, 0x001, 0x5D8, 0x8001, 0x000, 0x00A, 0x8002, 0x8000 - 1, 0x664, 0x8007]
    s = c.decode(words)
    assert c.encode(s) == words
    assert s.startswith(chr(0x3042) + chr(0x3001) + "{G:5D8}{n}")


def test_condition_table_and_voice_prefix_give_the_day():
    # Catches: reading table [1]'s record count from the wrong byte (S05 first misread it as
    # 8-byte records from +16), and taking a generic clip prefix (00, 9x) as a day.
    from boku4 import scriptpack

    t1 = struct.pack("<I3BBI", 28, 0, 0, 0, 2, 0) + struct.pack("<HHIHHI", 0x0B, 5, 15, 0x0A, 2, 7)
    raw = struct.pack("<4I", 3, 16, 20, 48) + b"\x00" * 4 + t1 + bytes([0x18, 1, 0, 0])
    ev = events.parse_event(0, 1, 0, raw)
    assert scriptpack.conditions(ev) == [(0x0B, 5, 15), (0x0A, 2, 7)]
    assert [scriptpack.voice_day(v) for v in ("150802_00", "003540_17", "900101_00", "320001_00")] == [15, None, None, 32]
