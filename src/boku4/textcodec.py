"""Lossless text notation for the game's u16 strings (research/event-bytecode.md).

  a character   a labeled glyph cell (not unsure); when cells share a label (vertical and
                horizontal punctuation, the two small-kana sets), only the lowest cell
  {G:5E9}       any other cell, by hex index (higher duplicates, unlabeled cells, 0x625+)
  {n}           0x8001 newline
  {p:120}       0x8002 page break with its parameter word (decimal)
  {X:8007}      any other control word, by hex value
decode(encode(s)) == s and encode(decode(w)) == w for every word list.
"""

from __future__ import annotations

import re

from boku4.events import NEWLINE, PAGE

_TOKEN = re.compile(r"\{(G|X):([0-9A-Fa-f]+)\}|\{n\}|\{p:(\d+)\}|.", re.S)
_RESERVED = set("{}\t\r\n")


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
            elif w >= 0x8000:
                out.append(f"{{X:{w:04X}}}")
            else:
                out.append(self.char.get(w) or f"{{G:{w:03X}}}")
            i += 1
        return "".join(out)

    def encode(self, s: str) -> list[int]:
        out = []
        for m in _TOKEN.finditer(s):
            tok = m.group(0)
            if m.group(1):
                out.append(int(m.group(2), 16))
            elif tok == "{n}":
                out.append(NEWLINE)
            elif m.group(3) is not None:
                out += [PAGE, int(m.group(3))]
            elif tok in self.index:
                out.append(self.index[tok])
            else:
                raise ValueError(f"no glyph for {tok!r} (U+{ord(tok):04X})")
        return out
