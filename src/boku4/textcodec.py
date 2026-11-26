"""Lossless text notation for the game's u16 strings (research/event-bytecode.md).

  a character   a labeled glyph cell (not unsure); when cells share a label (vertical and
                horizontal punctuation, the two small-kana sets), only the lowest cell
  {G:5E9}       any other cell, by hex index (higher duplicates, unlabeled cells, 0x625+)
  {n}           0x8001 newline
  {p:120}       0x8002 page break with its parameter word (decimal)
  {color} {/color}   0x8008 / 0x8009 second colour (research/text-effects.md)
  {num:5E}      a number field: 0x800A, the variable (here 0x5E), 0x8007, 0x8007. At message open the
                game writes the variable's value over these 4 words (research/text-effects.md)
  {X:8007}      any other control word, by hex value
decode(encode(s)) == s and encode(decode(w)) == w for every word list.
The tags are the effect tags translators write (docs/translation-format.md).
"""

from __future__ import annotations

import re

from boku4.events import NEWLINE, PAGE

COLOR_ON, COLOR_OFF = 0x8008, 0x8009
NUMBER_FIELD, NUMBER_PAD = 0x800A, 0x8007

_TOKEN = re.compile(
    r"\{(G|X|num):([0-9A-Fa-f]+)\}|\{n\}|\{p:(\d+)\}|\{color\}|\{/color\}|.", re.S)
_RESERVED = set("{}\t\r\n")
EFFECT = re.compile(r"\{color\}|\{/color\}|\{(?:num|X):([0-9A-Fa-f]+)\}")


def control_name(w: int) -> str:
    """Notation for a control word other than newline / page."""
    if w == COLOR_ON:
        return "{color}"
    if w == COLOR_OFF:
        return "{/color}"
    return f"{{X:{w:04X}}}"


def effects(s: str) -> list[str]:
    """The effect tags in a notation string, in order (lint compares Japanese and English)."""
    out = []
    for m in EFFECT.finditer(s):
        if m.group(0).startswith("{num:"):
            out.append(f"{{num:{int(m.group(1), 16):X}}}")
        else:
            out.append(control_name(int(m.group(1), 16)) if m.group(1) else m.group(0))
    return out


def number_field(var: int) -> list[int]:
    return [NUMBER_FIELD, var, NUMBER_PAD, NUMBER_PAD]


class Codec:
    def __init__(self, table: dict[int, tuple[str, str]]):
        """table: glyphs.tsv as loaded by font.load_table()."""
        seen: dict[str, list[int]] = {}
        for i, (ch, conf) in table.items():
            if len(ch) == 1 and conf != "unsure" and ch not in _RESERVED:
                seen.setdefault(ch, []).append(i)
        self.char = {min(v): ch for ch, v in seen.items()}   # duplicates: lowest cell is bare
        self.index = {ch: i for i, ch in self.char.items()}

    def decode(self, words: list[int]) -> str:
        out, i = [], 0
        while i < len(words):
            w = words[i]
            if w == NEWLINE:
                out.append("{n}")
            elif w == PAGE:
                out.append(f"{{p:{words[i + 1]}}}")
                i += 1
            elif w == NUMBER_FIELD and words[i + 2:i + 4] == [NUMBER_PAD] * 2 and i + 1 < len(words):
                out.append(f"{{num:{words[i + 1]:X}}}")
                i += 3
            elif w >= 0x8000:
                out.append(control_name(w))
            else:
                out.append(self.char.get(w) or f"{{G:{w:03X}}}")
            i += 1
        return "".join(out)

    def encode(self, s: str) -> list[int]:
        out = []
        for m in _TOKEN.finditer(s):
            tok = m.group(0)
            if m.group(1) == "num":
                out += number_field(int(m.group(2), 16))
            elif m.group(1):
                out.append(int(m.group(2), 16))
            elif tok == "{n}":
                out.append(NEWLINE)
            elif m.group(3) is not None:
                out += [PAGE, int(m.group(3))]
            elif tok == "{color}":
                out.append(COLOR_ON)
            elif tok == "{/color}":
                out.append(COLOR_OFF)
            elif tok in self.index:
                out.append(self.index[tok])
            else:
                raise ValueError(f"no glyph for {tok!r} (U+{ord(tok):04X})")
        return out
