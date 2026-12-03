"""System text (S08): every glyph-text surface outside the map events (formats: research/surfaces.md).

A surface is a set of texts in one file (or, for the AQ quiz, 82 files), found by a container path
and read in one of three shapes (u16 words; 0x8000 ends a string, 0x8001 is a line break):
  S  strings: each 0x8000-terminated string of a child is one text (0x8001 inside is a line break
     the translator may change: captions and descriptions).
  L  line list: the items between 0x8001 (and 0x8000) are the texts. The game looks items up by
     position, so the patcher refuses a replacement that holds 0x8000 or 0x8001 (item count fixed).
  Q  the AQ quiz block (after the audio, located by a 16-byte footer ending in PSTE), read as an L.
Empty items (blank list separators) are not texts. Ids are `CODE:child:item`, zero-padded decimal: the child's index in its OFS3 (the file number for
AQ) and the text's index in the child. Only a text's body words are replaced: the terminators,
separators, padding and everything else in the child are copied. No edit = the same bytes.
The code never has the shape of a map name (letter + 5 digits), so ids cannot collide with map ids.
"""

from __future__ import annotations

import hashlib
import random
import re
import struct
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from boku4 import config, ebtext
from boku4.containers import GzipMember, Ofs3, build_gzip, build_gzx, kind, parse_gzip, parse_gzx

END, NEWLINE = 0x8000, 0x8001
FOOTER = b"PSTE"
AQ_COUNT = 82


@dataclass(frozen=True)
class Part:
    path: tuple[int, ...]               # OFS3 child path from the file's payload to the archive that holds the texts
    children: tuple[int, ...] | None    # which of its children (None = every non-empty one)
    shape: str                          # "S" or "L"


@dataclass(frozen=True)
class Surface:
    code: str
    file: str                           # under cdimg/; the AQ file name has {n:02d} for the file number
    parts: tuple[Part, ...]
    row: str                            # the research/surfaces.tsv row this belongs to
    note: str = ""
    copies: tuple[tuple[str, tuple[tuple[int, int], ...]], ...] = ()   # (file, ((source child, copy child), ...)): byte copies

    def part(self, child: int) -> Part:
        return next(p for p in self.parts if p.children is None or child in p.children)

    @property
    def files(self) -> list[str]:
        return [self.file.format(n=n) for n in range(AQ_COUNT)] if "{n" in self.file else [self.file]


def _r(a: int, b: int) -> tuple[int, ...]:
    return tuple(range(a, b))


def _one(code: str, file: str, path: tuple[int, ...], children: tuple[int, ...], row: str, note: str = "",
         copies=()) -> Surface:
    return Surface(code, file, (Part(path, children, "L"),), row, note, copies)


def _maplist(code: str, src: str, child: int, mirrors: tuple[str, ...], note: str) -> Surface:
    """A line list in a map's child 10 (an OFS3 of window layouts and one text child): the list is byte-identical
    in every map of the place, so `src` is read and the mirrors get the same child (S11 part 3)."""
    path = lambda m: f"map_gz/M_{m}.bin.gz"
    return Surface(code, path(src), (Part((10,), (child,), "L"),), "map menu lists", note,
                   tuple((path(m), ((child, child),)) for m in mirrors))


SYSTEM, MUSI = "system/", "musi/"
_SUMO = "insect sumo lists"
SURFACES: tuple[Surface, ...] = (
    Surface("DIAC", SYSTEM + "submenu_diary.bin.gzx", (Part((8,), None, "S"),), "diary captions",
            "picture-diary sentences, one per OFS3 child (child 8)"),
    Surface("DIAS", SYSTEM + "submenu_diary.bin.gzx", (Part((10,), None, "S"),), "diary captions",
            "30 more captions (child 10)"),
    _one("DIAL", SYSTEM + "submenu_diary.bin.gzx", (7,), _r(0, 5), "diary lists",
         "insects, sea life, diary help, digits, places"),
    Surface("ITEM", SYSTEM + "submenu_item.bin.gzx", (Part((4,), _r(0, 28), "S"), Part((4,), _r(28, 31), "L")),
            "item/fish/monkeshi/food/insect submenus", "descriptions; then names, digits and the title as lists"),
    Surface("FISH", SYSTEM + "submenu_fish.bin.gzx",
            (Part((2,), _r(0, 34) + _r(37, 67), "S"), Part((2,), _r(34, 37), "L")),
            "item/fish/monkeshi/food/insect submenus", "fish and tackle descriptions, cooking hints; labels, names, digits"),
    Surface("MONK", SYSTEM + "submenu_monkeshi.bin.gzx",
            (Part((4,), _r(0, 31), "S"), Part((4,), _r(31, 34), "L")),
            "item/fish/monkeshi/food/insect submenus", "bios are 9-cell x 5-line columns (explicit line breaks)"),
    _one("FOOD", SYSTEM + "submenu_food.bin.gzx", (), _r(2, 7), "item/fish/monkeshi/food/insect submenus",
         "descriptions, names, digits, notices and title: each child a list"),
    _one("INSE", SYSTEM + "submenu_insect.bin.gzx", (), (4,), "item/fish/monkeshi/food/insect submenus",
         "release prompt and cage-full notices: five 0x8000 strings read as one list (choice rows stay put)"),
    _one("SAVE", SYSTEM + "saveload.bin.gzx", (), (3,), "menu line lists", "list ends with 0x8001, no 0x8000"),
    _one("MEDA", SYSTEM + "medal.bin.gzx", (), (2,), "menu line lists", "list ends with 0x8001, no 0x8000"),
    _one("MEMO", SYSTEM + "memories.bin.gzx", (), (3,), "menu line lists", "list ends with 0x8001, no 0x8000"),
    _one("CONF", SYSTEM + "submenu_config.bin.gzx", (), (2,), "menu line lists"),
    _one("FSHL", SYSTEM + "sysdata.bin", (24,), (0,), "menu line lists", "sysdata.bin[24][0]: fish names and counters"),
    _one("BIKE", SYSTEM + "sysdata.bin", (), (37,), "menu line lists", "sysdata.bin[37]: sub-screen and bike prompt"),
    _one("CTRL", SYSTEM + "sysdata.bin", (), (39,), "menu line lists", "sysdata.bin[39]: controls help"),
    _one("LABL", SYSTEM + "sysdata.bin", (46,), (0,), "menu line lists", "sysdata.bin[46][0]: nickname-sheet labels"),
    _one("BASE", MUSI + "basedata.bin", (), (4, 5, 13, 14, 15, 22), _SUMO,
         "species, street names, finish texts; children 13-15 are also in sumodata.bin[6..8]",
         ((MUSI + "sumodata.bin", ((13, 6), (14, 7), (15, 8))),)),
    _one("CARR", MUSI + "carrymusi.bin", (), (1,), _SUMO),
    _one("FAVO", MUSI + "favorite_data.bin", (), (1,), _SUMO),
    _one("JUMB", MUSI + "jumbo_data.bin", (), (1,), _SUMO),
    _one("MTCH", MUSI + "matchrecode.bin", (), (1,), _SUMO),
    _one("KAGO", MUSI + "musikago_data.bin", (), (2,), _SUMO),
    _one("KEIK", MUSI + "musikeikoteam.bin", (), (1,), _SUMO),
    _one("NAME", MUSI + "musinameentry.bin", (), (1,), _SUMO),
    _one("TEAM", MUSI + "musiteamedit.bin", (), (1,), _SUMO),
    _one("TOUR", MUSI + "musitournament.bin", (), (1,), _SUMO),
    _one("TRAD", MUSI + "tradenote.bin", (), (1,), _SUMO),
    _one("VIEW", MUSI + "viewstate_data.bin", (), (1, 2), _SUMO, "child 2 holds 422 move names"),
    _one("MSUM", MUSI + "msumo2tx_sys.bin.gzx", (7,), (4,), _SUMO, "msumo2tx_sys.bin.gzx[7][4]"),
    _one("KESI", "kesigomu/kesidata.bin", (), (3,), "eraser sumo list", "the result message is built from fragments"),
    _one("NENT", SYSTEM + "nameentry.bin.gzx", (), (2,), "name entry",
         "prompts and tab labels (0-10), then the keys: class pickers (11, 12) and the keyboard lines (13-48, "
         "left and right block of each line, hiragana then katakana); list ends with 0x8001, no 0x8000"),
    _maplist("SHOP", "B05000", 1, ("B05001", "B05100", "B05101", "B05200", "B05201", "B06000", "B06100", "B06200",
                                   "C05000", "C05100"),
             "the shop menu (Yoshida's and the other two): choice, buy screen, bottle return, goods, 'have none'"),
    _maplist("TURI", "B01000", 2, ("B01100", "B01200", "B01201", "B02000", "B02100", "B02200", "B02201", "B03000",
                                   "B03100", "B03200", "B13000", "B13001", "B13002", "B13100", "B13101", "B13102",
                                   "B13200", "B13201", "B13202", "B13203", "C06000", "C06100", "C09000", "C09100",
                                   "C10000", "C10100", "D01000", "D01100", "D03000", "D03001", "D03100", "D03101",
                                   "D22000", "D22100", "E12000", "E12100", "E12200", "F02000", "F02100", "F03100",
                                   "F04000", "F04100"),
             "fishing: quit prompt and yes/no (one 0x8000 list), then the bait picker and catch counters"),
    _maplist("KIGA", "A16000", 2, ("A16001", "A16100", "A16200"),
             "changing clothes at home (prompt, yes/no, parts, clothes) and the diary tutorial"),
    _maplist("TAIK", "B24001", 2, ("B24101", "B24201"), "the drum session with Taiyo: prompts"),
    _maplist("HINT", "B09000", 1, ("B09100", "B09200", "B10000", "B10001", "B10100", "B10200"),
             "the field hint to equip the bug net"),
    _one("QIXP", "subgame/qix.bin", (), (2,), "qix prompts"),
    _one("QIXM", "subgame/qix_manual.bin", (), (2,), "qix prompts"),
    Surface("AQ", "sound/aq/AQ{n:02d}.sgd", (Part((), None, "Q"),), "AQ quiz",
            "child = file number; question, answers, then the three character lines; the last item (the answer index) is no text"),
)
BY_CODE = {s.code: s for s in SURFACES}
assert len(BY_CODE) == len(SURFACES) and not any(re.fullmatch(r"[A-Z]\d{5}", c) or c == "SYS14" for c in BY_CODE)


# ---------------------------------------------------------------- ids and words

def text_id(code: str, child: int, item: int) -> str:
    return f"{code}:{child:03d}:{item:03d}"


def parse_id(i: str) -> tuple[str, int, int]:
    c, a, b = i.split(":")
    return c, int(a), int(b)


def is_sys(i: str) -> bool:
    code = i.split(":", 1)[0]
    return code in BY_CODE or code == ebtext.CODE


def shape_of(i: str) -> str:
    """"S", "L" or "Q" (an AQ text counts as a list item) for a system id. An EBOOT text (boku4.ebtext) is a
    fixed string: it never wraps and gets no pages, so it counts as "L"."""
    code, child, _ = parse_id(i)
    if code == ebtext.CODE:
        return "L"
    return BY_CODE[code].part(child).shape


def digest(words: list[int]) -> str:
    """Group hash. Salted, so a system text never shares a group (and an English row) with a map line."""
    return hashlib.sha1(b"sys" + struct.pack(f"<{len(words)}H", *words)).hexdigest()[:12]


def stub(i: str) -> str:
    """The `--fill id` text: the last two id fields, unpadded, e.g. `[8:12]`."""
    _, child, item = parse_id(i)
    return f"[{child}:{item}]"


def to_words(b: bytes) -> list[int]:
    if len(b) % 2:
        raise ValueError("odd byte count in a text child")
    return list(struct.unpack(f"<{len(b) // 2}H", b))


def to_bytes(w: list[int]) -> bytes:
    return struct.pack(f"<{len(w)}H", *w)


def spans(w: list[int], shape: str) -> list[tuple[int, int]]:
    """(start, end) of every text body in `w`. S: strings between 0x8000. L/Q: items between 0x8001 and
    0x8000. A 0x8000 straight after a 0x8001 closes the list and is no item; zero padding after the last
    terminator is no item; a non-zero tail with no terminator is one."""
    seps = (END,) if shape == "S" else (END, NEWLINE)
    out, s, prev = [], 0, 0
    for i, x in enumerate(w):
        if x in seps:
            if not (i == s and x == END and prev == NEWLINE):
                out.append((s, i))
            s, prev = i + 1, x
    if s < len(w) and any(w[s:]):
        out.append((s, len(w)))
    return out


def items(b: bytes, shape: str) -> list[list[int]]:
    w = to_words(b)
    return [w[s:e] for s, e in spans(w, shape)]


def splice(b: bytes, shape: str, new: dict[int, list[int]]) -> bytes:
    """`b` with text bodies replaced ({item: words}). Refuses what would change the item count."""
    w = to_words(b)
    sp = spans(w, shape)
    for k in sorted(new, reverse=True):
        if not 0 <= k < len(sp):
            raise ValueError(f"no item {k} ({len(sp)} items)")
        bad = {END, NEWLINE} if shape != "S" else {END}
        if bad & set(new[k]):
            raise ValueError(f"item {k}: a line list cannot gain or lose items (0x8000/0x8001 inside)"
                             if shape != "S" else f"item {k}: 0x8000 inside a string")
        w[sp[k][0]:sp[k][1]] = new[k]
    out = to_bytes(w)
    return b if out == b else out


# ---------------------------------------------------------------- the AQ block

def aq_block(b: bytes) -> tuple[int, int]:
    """(offset, size) of the text block: the 16-byte footer is u32 offset, u32 offset, u32 size, "PSTE"."""
    off, off2, size, magic = struct.unpack("<4I", b[-16:])
    if magic != struct.unpack("<I", FOOTER)[0] or off != off2 or off + size > len(b) - 16 or size % 2:
        raise ValueError("not an AQ file with a PSTE footer")
    return off, size


def aq_items(b: bytes) -> list[list[int]]:
    """The block's 0x8000-separated items as the game reads them (research/surfaces.md, AQ): the question
    and answers (0x8001 rows: the choice text), the character lines (a line may hold a 0x8001), and last
    the answer index, one cell 0-2 that the quiz stores in script variable 0xBF. The index is no text."""
    off, size = aq_block(b)
    out, cur = [], []
    for x in to_words(b[off:off + size]):
        if x == END:
            out.append(cur)
            cur = []
        else:
            cur.append(x)
    return out


def aq_splice(b: bytes, new: dict[int, list[int]]) -> bytes:
    """AQ file with its items replaced. The block is padded with zeros to 16 bytes and the footer's size follows."""
    off, size = aq_block(b)
    blk = splice(b[off:off + size], "Q", new)
    if blk == b[off:off + size]:
        return b
    padded = -(-len(blk) // 16) * 16
    return b[:off] + blk + bytes(padded - len(blk)) + struct.pack("<3I", off, off, len(blk)) + FOOTER


# ---------------------------------------------------------------- files

def unwrap(b: bytes) -> tuple[str, GzipMember | None, bytes]:
    k = kind(b)
    if k == "gzx":
        m = parse_gzx(b)
        return k, m, m.data
    if k == "gzip":
        m = parse_gzip(b)
        return k, m, m.data
    return k, None, b


def wrap(k: str, m: GzipMember | None, data: bytes, level: int) -> bytes:
    if m is None:
        return data
    m.data = data
    return build_gzx(m, level) if k == "gzx" else build_gzip(m, level)


def archive(data: bytes, path: tuple[int, ...]) -> Ofs3:
    for p in path:
        data = Ofs3(data).child(p)
    return Ofs3(data)


def file_texts(s: Surface, rel: str, data: bytes) -> Iterator[tuple[str, list[int]]]:
    """(id, words) in `data` (the bytes of `rel`, one of the surface's primary files)."""
    if s.parts[0].shape == "Q":
        n = int(re.search(r"AQ(\d+)", rel).group(1))
        its = items(data[slice(*_aq_span(data))], "Q")
        for k, w in enumerate(its[:-1]):     # the last item is the answer index, not text (aq_items)
            if w:
                yield text_id(s.code, n, k), w
        return
    payload = unwrap(data)[2]
    for part in s.parts:
        o = archive(payload, part.path)
        for c in part.children if part.children is not None else [i for i, e in enumerate(o.entries) if e.size]:
            for k, w in enumerate(items(o.child(c), part.shape)):
                if w:       # blank separator items are not texts (their index still counts)
                    yield text_id(s.code, c, k), w


FILLABLE = ("DIAC",)    # surfaces whose empty children a row may fill (D-030: captions of the free drawings)
_blank: set[str] | None = None


def blank_slots(disc: Path | None = None) -> set[str]:
    """Ids (item 0) of the empty children (size 0) of the FILLABLE one-string-per-child surfaces: the entry
    exists but holds no text, so `extract` lists no Japanese for it. A row may give it one English string
    (lint and build accept it; `Ofs3.rewrite` appends the data)."""
    global _blank
    if _blank is None or disc is not None:
        root = (disc or config.DISC) / "cdimg"
        out: set[str] = set()
        for code in FILLABLE:
            s = BY_CODE[code]
            for rel in s.files:
                payload = unwrap((root / rel).read_bytes())[2]
                for part in s.parts:
                    o = archive(payload, part.path)
                    if part.shape == "S" and part.children is None:
                        out |= {text_id(code, c, 0) for c, e in enumerate(o.entries) if not e.size}
        _blank = out
    return _blank


def _aq_span(b: bytes) -> tuple[int, int]:
    off, size = aq_block(b)
    return off, off + size


def surface_texts(s: Surface, read: Callable[[str], bytes]) -> Iterator[tuple[str, list[int]]]:
    for rel in s.files:
        yield from file_texts(s, rel, read(rel))


def all_texts(disc: Path | None = None) -> Iterator[tuple[str, list[int]]]:
    """Every system text (id, words), surface by surface in registry order."""
    root = (disc or config.DISC) / "cdimg"
    for s in SURFACES:
        yield from surface_texts(s, lambda rel: (root / rel).read_bytes())


def targets(i: str) -> list[tuple[str, int]]:
    """The (file, child) places a text id is written to: its own and its byte-copy mirrors."""
    code, child, _ = parse_id(i)
    s = BY_CODE[code]
    out = [(s.file.format(n=child) if "{n" in s.file else s.file, child)]
    for rel, pairs in s.copies:
        out += [(rel, dst) for src, dst in pairs if src == child]
    return out


def by_file(reps: dict[str, list[int]]) -> dict[str, dict[str, list[int]]]:
    """{file: {id: words}} for every file the ids touch (mirrors included)."""
    out: dict[str, dict[str, list[int]]] = {}
    for i, w in reps.items():
        for rel, _ in targets(i):
            out.setdefault(rel, {})[i] = w
    return out


def patch_file(rel: str, data: bytes, reps: dict[str, list[int]], level: int = 9) -> bytes:
    """The file `rel` (as on the disc, possibly already patched by something else) with the system texts
    in `reps` ({id: words}) replaced. Ids for other files are ignored. Unchanged -> the same bytes
    (gzip/gzx are recompressed only when something changed)."""
    per: dict[tuple[str, int], dict[int, list[int]]] = {}
    for i, w in reps.items():
        code, child, item = parse_id(i)
        if any(r == rel for r, _ in targets(i)):
            per.setdefault((code, child), {})[item] = w
    if not per:
        return data
    if rel.startswith("sound/aq/"):
        (code, _), new = next(iter(per.items()))
        return aq_splice(data, new)
    k, m, payload = unwrap(data)
    edits: dict[tuple[int, ...], dict[int, bytes]] = {}
    for (code, child), new in per.items():
        s = BY_CODE[code]
        dst = next(d for r, d in targets(text_id(code, child, 0)) if r == rel)
        part = s.part(child)
        old = archive(payload, part.path).child(dst)
        if not old and code in FILLABLE and set(new) == {0}:     # an empty child (blank_slots): one new string
            edits.setdefault(part.path, {})[dst] = to_bytes(new[0] + [END])
            continue
        edits.setdefault(part.path, {})[dst] = splice(old, part.shape, new)
    out = _apply(payload, edits)
    return data if out == payload else wrap(k, m, out, level)


def _apply(b: bytes, edits: dict[tuple[int, ...], dict[int, bytes]]) -> bytes:
    """Replace children at nested paths; every archive on the way is rewritten by the splice writer."""
    o = Ofs3(b)
    reps = dict(edits.get((), {}))
    deeper: dict[int, dict[tuple[int, ...], dict[int, bytes]]] = {}
    for p, e in edits.items():
        if p:
            deeper.setdefault(p[0], {})[p[1:]] = e
    for first, sub in deeper.items():
        reps[first] = _apply(o.child(first), sub)
    return o.rewrite({i: v for i, v in reps.items() if v != o.child(i)})


# ---------------------------------------------------------------- gate

def check(texts: dict[str, str], enc: Callable[[str], list[int]], disc: Path | None = None, stress: bool = True,
          log=print) -> bool:
    """Gate, one line per surface. `texts` is {id: notation} (work/text/ja.tsv), `enc` the codec's encode.
    Null: every text through notation -> words -> patch gives the same file bytes, and a mirror copy still
    equals its source. Stress: grow every text by 1-40 random words (items re-parse as grown), shrink back
    (the original parse again). Not the same bytes after growth: the OFS3 splice leaves alignment padding."""
    root = (disc or config.DISC) / "cdimg"
    rng = random.Random(8)
    cache: dict[str, bytes] = {}

    def read(rel: str) -> bytes:
        if rel not in cache:
            cache[rel] = (root / rel).read_bytes()
        return cache[rel]

    all_ok = True
    for s in SURFACES:
        orig = dict(surface_texts(s, read))
        ok = set(orig) == {i for i in texts if i.split(":", 1)[0] == s.code}
        reps = {i: enc(texts[i]) for i in orig if i in texts}
        why = "" if ok else "ids differ from the table"
        files = {rel: {i: w for i, w in reps.items() if any(r == rel for r, _ in targets(i))}
                 for rel in {r for i in orig for r, _ in targets(i)}}
        null = ok and all(patch_file(rel, read(rel), r) == read(rel) for rel, r in files.items())
        for rel, pairs in s.copies:
            for src, dst in pairs:
                a, b = (archive(unwrap(read(r))[2], s.parts[0].path) for r in (s.file, rel))
                null = null and a.child(src) == b.child(dst)
        grown_ok = shrunk_ok = True
        if null and stress:
            grown = {i: w + [rng.randrange(0x600) for _ in range(rng.randint(1, 40))] for i, w in orig.items()}
            files = by_file(grown)
            patched = {rel: patch_file(rel, read(rel), r, level=1) for rel, r in files.items()}
            back = {rel: patch_file(rel, patched[rel], by_file(orig)[rel], level=1) for rel in files}
            primary = lambda src: (lambda rel: src[rel] if rel in src else read(rel))
            grown_ok = dict(surface_texts(s, primary(patched))) == grown
            shrunk_ok = dict(surface_texts(s, primary(back))) == orig
            for rel, pairs in s.copies:       # the copies must have followed the source
                a, b = (archive(unwrap(patched[r])[2], s.parts[0].path) for r in (s.file, rel))
                grown_ok = grown_ok and all(a.child(src) == b.child(dst) for src, dst in pairs)
        good = ok and null and grown_ok and shrunk_ok
        all_ok &= good
        shape = "/".join(sorted({p.shape for p in s.parts}))
        log(f"  {s.code} {s.row}: {len(orig)} texts in {len(s.files)} file(s), shape {shape}, "
            f"null {'ok' if null else 'FAIL'}{why and ' (' + why + ')'}"
            + (f", stress {'ok' if grown_ok and shrunk_ok else 'FAIL'}" if stress else ""))
    return all_ok
