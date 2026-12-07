"""Translation files and `build --lang` (format: docs/translation-format.md).

translation/<lang>/
  dayNN.tsv, any.tsv   id <TAB> speaker <TAB> text, one row per distinct Japanese line (our English only)
  status.tsv           id <TAB> status  (undrafted -> drafted -> reviewed -> checked -> rendered -> finalized)
  locked.tsv           id <TAB> digest <TAB> ruling  (owner-locked wording: the digest of speaker+text)
  joke-names.tsv       term <TAB> ids <TAB> ruling   (optional; lint requires the term in each listed row)

A row's id names a text; the row translates every text with the same Japanese (the same hash in
the local work/text/ja.tsv). A later row whose id is in the same group overrides only its own id.
The Japanese is joined in at run time from the user's import and is never written here.
"""

from __future__ import annotations

import hashlib
import re
import tomllib
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from pathlib import Path

from boku4 import config, ebtext, subtitles, systext, textcodec, vwf

ROOT = config.ASSETS / "translation"
HEADER = "id\tspeaker\ttext"
STATUSES = ("undrafted", "drafted", "reviewed", "checked", "rendered", "finalized")
COMMENT_KINDS = ("NOTE", "UNSURE", "VOICE", "EFFECT", "JOKE", "DASH")
PAGE_SEP = " // "
_TAG = re.compile(r"\{(G|X|num):([0-9A-Fa-f]+)\}|\{n\}|\{color\}|\{/color\}|\{empty\}|.", re.S)
EMPTY = "{empty}"   # a translated text with no cells: a menu piece whose words moved into the piece before it


@dataclass
class Row:
    id: str
    speaker: str
    text: str
    file: str
    line: int
    comments: list[tuple[str, str]] = field(default_factory=list)   # (kind, text)

    def digest(self) -> str:
        return hashlib.sha1(f"{self.speaker}\t{self.text}".encode("utf-8")).hexdigest()[:12]


def lang_dir(lang: str) -> Path:
    return ROOT / lang


def text_files(lang: str) -> list[Path]:
    return sorted(p for p in lang_dir(lang).glob("*.tsv") if p.stem not in ("status", "locked", "joke-names"))


def parse(path: Path) -> list[Row]:
    """Rows of one translation file. `# KIND text` lines attach to the row above them."""
    rows: list[Row] = []
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != HEADER:
        raise ValueError(f"{path.name}: first line must be {HEADER!r}")
    for n, line in enumerate(lines[1:], start=2):
        if not line.strip():
            continue
        if line.startswith("#"):
            body = line[1:].strip()
            kind, _, rest = body.partition(" ")
            if rows and kind in COMMENT_KINDS:
                rows[-1].comments.append((kind, rest.strip()))
            continue
        f = line.split("\t")
        if len(f) != 3:
            raise ValueError(f"{path.name}:{n}: expected 3 tab-separated fields, got {len(f)}")
        rows.append(Row(f[0], f[1], f[2], path.name, n))
    return rows


def load(lang: str) -> list[Row]:
    out: list[Row] = []
    for p in text_files(lang):
        out += parse(p)
    return out


def load_status(lang: str) -> dict[str, str]:
    p = lang_dir(lang) / "status.tsv"
    if not p.is_file():
        return {}
    out = {}
    for line in p.read_text(encoding="utf-8").splitlines()[1:]:
        if line and not line.startswith("#"):
            i, s = line.split("\t")[:2]
            out[i] = s
    return out


def write_status(lang: str, status: dict[str, str], order: list[str]) -> None:
    rows = ["id\tstatus"] + [f"{i}\t{status[i]}" for i in order if i in status]
    (lang_dir(lang) / "status.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")


def set_status(lang: str, targets: list[str], new: str, force: bool = False) -> dict[str, int]:
    """`boku4 status --set`: targets are TSV paths or row ids. Rows already at `reviewed` or later are skipped
    unless `force`; a row with no text may only be `undrafted`. Keeps status.tsv's order."""
    if new not in STATUSES:
        raise ValueError(f"status must be one of {', '.join(STATUSES)}")
    rows = load(lang)
    ids: list[str] = []
    for t in targets:
        if t.lower().endswith(".tsv"):
            hit = [r.id for r in rows if Path(t).name == r.file]
        else:
            hit = [r.id for r in rows if r.id == t]
        if not hit:
            raise ValueError(f"no rows for {t!r}")
        ids += hit
    status = load_status(lang)
    order = list(status) + [r.id for r in rows if r.id not in status]
    empty = {r.id for r in rows if not (r.text or r.speaker)}
    res = {"set": 0, "skipped": 0, "refused": 0}
    for i in dict.fromkeys(ids):
        cur = status.get(i, "undrafted")
        if not force and STATUSES.index(cur) >= STATUSES.index("reviewed"):
            res["skipped"] += 1
        elif i in empty and new != "undrafted":
            res["refused"] += 1
        else:
            status[i] = new
            res["set"] += 1
    write_status(lang, status, order)
    return res


def status_counts(lang: str) -> tuple[Counter, dict[str, Counter]]:
    """Rows per status, overall and per translation file."""
    status = load_status(lang)
    total: Counter = Counter()
    per: dict[str, Counter] = {}
    for r in load(lang):
        s = status.get(r.id, "undrafted")
        total[s] += 1
        per.setdefault(r.file, Counter())[s] += 1
    return total, per


def load_locked(lang: str) -> dict[str, tuple[str, str]]:
    p = lang_dir(lang) / "locked.tsv"
    if not p.is_file():
        return {}
    out = {}
    for line in p.read_text(encoding="utf-8").splitlines()[1:]:
        if line and not line.startswith("#"):
            i, d, r = (line.split("\t") + ["", ""])[:3]
            out[i] = (d, r)
    return out


def load_joke_names(lang: str) -> list[tuple[str, list[str], str]]:
    """joke-names.tsv (optional): (term, id items, ruling). An item is an id (or id prefix), or an id whose
    last field is a range such as `A03200:015:00-05`."""
    p = lang_dir(lang) / "joke-names.tsv"
    if not p.is_file():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines()[1:]:
        if line.strip() and not line.startswith("#"):
            t, ids, r = (line.split("\t") + ["", ""])[:3]
            out.append((t, [x.strip() for x in ids.split(",") if x.strip()], r))
    return out


_RANGE = re.compile(r"^(.*?:)(\d+)-(\d+)$")


def expand_ids(item: str, all_ids: list[str]) -> list[str]:
    """Row ids an item of joke-names.tsv names: the id itself and its sub-rows, or for a range
    (`A03200:015:00-05`, `B12000:000-009`) every id whose field at the range position is inside it."""
    m = _RANGE.match(item)
    if m:
        head, lo, hi = m.group(1), int(m.group(2)), int(m.group(3))
        pre = head[:-1].split(":")
        k = len(pre)                          # the range sits in the field after the prefix
        out = []
        for i in all_ids:
            f = i.split(":")
            if len(f) > k and f[:k] == pre and f[k].isdigit() and lo <= int(f[k]) <= hi:
                out.append(i)
        return out
    return [i for i in all_ids if i == item or i.startswith(item + ":")]


def lock(lang: str, ids: list[str], ruling: str) -> tuple[int, int]:
    """Add rows to locked.tsv with the digest of their current wording (owner-ruled; lint then refuses any
    change). An id already locked keeps its entry unless its digest is the same (then only the ruling is kept).
    Returns (added, already locked)."""
    if not ruling:
        raise ValueError("a lock needs the ruling that made it (for example D-009.8)")
    rows = {r.id: r for r in load(lang)}
    unknown = [i for i in ids if i not in rows or not (rows[i].text or rows[i].speaker)]
    if unknown:
        raise ValueError(f"no translated row for {', '.join(unknown[:5])}")
    p = lang_dir(lang) / "locked.tsv"
    have = load_locked(lang)
    lines = [f"{i}\t{rows[i].digest()}\t{ruling}\n" for i in dict.fromkeys(ids) if i not in have]
    body = p.read_text(encoding="utf-8") if p.is_file() else "id\tdigest\truling\n"
    p.write_text(body + "".join(lines), encoding="utf-8", newline="\n")
    return len(lines), len(set(ids)) - len(lines)


# --- the Japanese side (local only) ------------------------------------------------------

@dataclass
class Japanese:
    """The user's local text table: ids, groups of identical lines, and game order."""
    text: dict[str, str]          # id -> Japanese notation (never written to the repo)
    voice: dict[str, str]
    group: dict[str, str]         # id -> hash
    members: dict[str, list[str]] # hash -> ids
    order: list[str]              # canonical ids (first of each group) in game order
    day: dict[str, str]           # canonical id -> "01".."32", "any" or "sys" (system text: boku4.systext)
    choice: set[str] = field(default_factory=set)   # ids shown as choice lists (work/text/choices.tsv)

    def unwrapped(self, i: str) -> bool:
        """System text and choice lists keep their rows as written: no dialogue wrap or pages."""
        return systext.is_sys(i) or i in self.choice

    @classmethod
    def load(cls, ja_tsv: Path | None = None, scenes_tsv: Path | None = None) -> "Japanese":
        ja_tsv = ja_tsv or config.WORK / "text" / "ja.tsv"
        scenes_tsv = scenes_tsv or config.WORK / "text" / "scenes.tsv"
        for p, verb in ((ja_tsv, "extract"), (scenes_tsv, "script-pack")):
            if not p.is_file():
                raise FileNotFoundError(f"{p} missing: run `boku4 {verb}` first")
        text, voice, group, members = {}, {}, {}, defaultdict(list)
        for line in ja_tsv.read_text(encoding="utf-8").splitlines()[1:]:
            i, h, v, t = line.split("\t")
            text[i], voice[i], group[i] = t, v, h
            members[h].append(i)
        order, day = [], {}
        for line in scenes_tsv.read_text(encoding="utf-8").splitlines()[1:]:
            i, d, _src, _scene, _voiced, dup = line.split("\t")
            if not dup and i in group:
                order.append(i)
                day[i] = d if d in ("any", "sys") else f"{int(d):02d}"
        cp = ja_tsv.with_name("choices.tsv")
        choice = ({ln.split("\t")[0] for ln in cp.read_text(encoding="utf-8").splitlines()[1:] if ln}
                  if cp.is_file() else set())
        if ja_tsv == config.WORK / "text" / "ja.tsv":    # the real import: add the subtitle rows (S14)
            subtitles.extend(text, group, members, order, day)
        return cls(text, voice, group, dict(members), order, day, choice)


def init(lang: str, ja: Japanese, log=print) -> int:
    """Add a stub row (no text) for every Japanese group no file covers yet. Never touches existing rows."""
    d = lang_dir(lang)
    d.mkdir(parents=True, exist_ok=True)
    covered = {ja.group[r.id] for r in load(lang) if r.id in ja.group}
    new: dict[str, list[str]] = defaultdict(list)
    for i in ja.order:
        if ja.group[i] not in covered:
            new[f"sys-{i.split(':', 1)[0].lower()}" if ja.day[i] == "sys" else ja.day[i]].append(i)
    added = 0
    for day, ids in sorted(new.items()):
        p = d / (f"{day}.tsv" if day.startswith("sys-") else "any.tsv" if day == "any"
                 else subtitles.FILES[day] if day in subtitles.FILES else f"day{day}.tsv")
        body = p.read_text(encoding="utf-8") if p.is_file() else HEADER + "\n"
        body += "".join(f"{i}\t\t\n" for i in ids)
        p.write_text(body, encoding="utf-8", newline="\n")
        added += len(ids)
    status = load_status(lang)
    rows = load(lang)
    for r in rows:
        status.setdefault(r.id, "undrafted")
    write_status(lang, status, [r.id for r in rows])
    lk = d / "locked.tsv"
    if not lk.is_file():
        lk.write_text("id\tdigest\truling\n", encoding="utf-8", newline="\n")
    log(f"tl-init: {added} stub rows added in {d} ({len(rows)} rows, {len(ja.members)} Japanese groups)")
    return added


# --- English -> words ---------------------------------------------------------------------

def layout_section(lang: str) -> str:
    """The layout.toml [dialogue.<lang>] section, falling back to the English box."""
    d = tomllib.loads(vwf.LAYOUT.read_text(encoding="utf-8"))["dialogue"]
    return lang if lang in d else "en"


def speaker_format(lang: str = "en") -> str:
    d = tomllib.loads(vwf.LAYOUT.read_text(encoding="utf-8"))["dialogue"][layout_section(lang)]
    return d.get("speaker_format", "{speaker}: {text}")


def compose(speaker: str, text: str, fmt: str) -> str:
    return fmt.format(speaker=speaker, text=text) if speaker else text


def cells(text: str, charmap: dict[str, int]) -> list[int]:
    """English with tags -> cells and control words. ` // ` becomes a bare PAGE (a forced page)."""
    out: list[int] = []
    for k, seg in enumerate(text.split(PAGE_SEP)):
        if k:
            out.append(vwf.PAGE)
        for m in _TAG.finditer(seg):
            tok = m.group(0)
            if m.group(1) == "num":
                out += textcodec.number_field(int(m.group(2), 16))
            elif m.group(1):
                out.append(int(m.group(2), 16))
            elif tok == "{n}":
                out.append(vwf.NEWLINE)
            elif tok == "{color}":
                out.append(textcodec.COLOR_ON)
            elif tok == "{/color}":
                out.append(textcodec.COLOR_OFF)
            elif tok == EMPTY:
                pass
            elif tok in charmap:
                out.append(charmap[tok])
            else:
                raise ValueError(f"no Latin glyph for {tok!r} (U+{ord(tok):04X})")
    return out


@dataclass
class Layout:
    charmap: dict[str, int]
    widths: vwf.Widths
    box: vwf.Box
    fmt: str
    system: dict = field(default_factory=dict)   # layout.toml [system.<CODE>] sections: max_px, max_lines, fixed_advance
    choice_px: int = 0                           # layout.toml [choice] max_px: widest choice row (asm/choice.asm box)
    plain_widths: vwf.Widths | None = None       # dark text draws plain twins (latinfont.build_twins)

    @classmethod
    def load(cls, lang: str = "en") -> "Layout":
        from boku4 import latinfont
        doc = tomllib.loads(vwf.LAYOUT.read_text(encoding="utf-8"))
        cm, widths = latinfont.load_charmap(), vwf.Widths.load()
        twins = latinfont.load_charmap(latinfont.TWINS) if latinfont.TWINS.is_file() else {}
        plain = widths.twinned({cm[ch]: cell for ch, cell in twins.items()})
        return cls(cm, widths, vwf.Box.load(section=layout_section(lang)),
                   speaker_format(lang), doc.get("system", {}), int(doc.get("choice", {}).get("max_px", 0)), plain)

    def widths_for(self, code: str) -> vwf.Widths:
        """`[system.<CODE>] plain = true`: the surface draws in a dark colour, so it measures plain twins."""
        if self.system.get(code, {}).get("plain") and self.plain_widths is not None:
            return self.plain_widths
        return self.widths

    def words(self, row: Row) -> list[int]:
        c = cells(compose(row.speaker, row.text, self.fmt), self.charmap)
        return vwf.wrap(c, self.charmap[" "], self.widths, self.box)


def system_box(layout: Layout, sid: str) -> vwf.Box | None:
    """The wrap box of system id `sid`: its `[system.<CODE>]` `max_px` as the row width, all rows on one page,
    `fixed_advance` from the section or else the dialogue box. None when `max_px` is unset or `sid` is not system text."""
    if not systext.is_sys(sid):
        return None
    sec = layout.system.get(systext.parse_id(sid)[0], {})
    if not sec.get("max_px"):
        return None
    return replace(layout.box, max_width=int(sec["max_px"]), lines_per_page=10 ** 6,
                   fixed_advance=int(sec.get("fixed_advance", layout.box.fixed_advance)))


def system_fit(row: Row, layout: Layout, sid: str | None = None) -> tuple[list[int], list[str]]:
    """A system row as words for text id `sid` (default the row's own), and what does not fit its `max_px`.

    Menus are not dialogue: no pages. An S id (one string per child) wraps to `max_px` when its section sets
    it (an explicit `{n}` still breaks); an L id (a fixed list item) never wraps. Build and lint both call this.
    """
    sid = sid or row.id
    c = cells(compose(row.speaker, row.text, layout.fmt), layout.charmap)
    box = system_box(layout, sid)
    if box is None:
        return c, []
    code = systext.parse_id(sid)[0]
    sec = layout.system[code]
    widths = layout.widths_for(code)
    problems = []
    if systext.shape_of(sid) != "S":
        wide = vwf.measure(c, widths, box)
        if wide > box.max_width:
            problems.append(f"{sid}: list item is {wide}px, wider than max_px {box.max_width}")
        return c, problems
    words = vwf.wrap(c, layout.charmap[" "], widths, box)
    rows = words.count(vwf.NEWLINE) + 1
    if sec.get("max_lines") and rows > int(sec["max_lines"]):
        problems.append(f"{sid}: needs {rows} rows, max_lines is {sec['max_lines']}")
    return words, problems


def choice_problems(row: Row, layout: Layout) -> list[str]:
    """Choice rows wider than `[choice] max_px` (the English box of asm/choice.asm; rows never wrap)."""
    if not layout.choice_px:
        return []
    out = []
    for k, part in enumerate(row.text.split("{n}")):
        wide = vwf.measure(cells(part, layout.charmap), layout.widths, layout.box)
        if wide > layout.choice_px:
            out.append(f"choice row {k} is {wide}px, wider than max_px {layout.choice_px}")
    return out


def system_words(row: Row, layout: Layout, sid: str | None = None) -> list[int]:
    """A system row as words (see `system_fit`). `{n}` stays."""
    return system_fit(row, layout, sid)[0]


CENTRE = 0x8040     # + n: centre the next line on n full-width cells (asm/vwf.asm `vwf_centre`); n < 64
_JA_SKIP = re.compile(r"\{(?:color|/color|p:\d+|X:[0-9A-Fa-f]+)\}")


def ja_cells(ja_text: str) -> int:
    """The longest line of a Japanese notation string, in cells (a number field shows up to 3 digits)."""
    out = 0
    for line in ja_text.split("{n}"):
        line = _JA_SKIP.sub("", re.sub(r"\{num:[0-9A-Fa-f]+\}", "000", line))
        out = max(out, len(re.findall(r"\{G:[0-9A-Fa-f]+\}|.", line)))
    return out


def centred(layout: Layout, sid: str) -> bool:
    """`[system.<CODE>] centre`: true (every child) or a list of child numbers whose texts the game centres
    with fixed x positions measured for the Japanese (research/renderer.md "Menu text")."""
    if not systext.is_sys(sid):
        return False
    code, child, _ = systext.parse_id(sid)
    c = layout.system.get(code, {}).get("centre", False)
    return c is True or (isinstance(c, list) and child in c)


KEY = 0x8080        # the next cell is a key: drawn centred in the fixed advance (asm/vwf.asm `vwf_key`)
GAP = 0x000         # a full-width space: a gap between keys (no key there)


def key_item(layout: Layout, sid: str) -> bool:
    """`[system.<CODE>] keys`: item numbers whose cells are keyboard keys (one cell per key)."""
    if not systext.is_sys(sid):
        return False
    code, _, item = systext.parse_id(sid)
    return item in layout.system.get(code, {}).get("keys", [])


def add_keys(words: list[int]) -> list[int]:
    """A KEY marker before every key cell (gaps and control words get none)."""
    out = []
    for w in words:
        if w != GAP and w < 0x8000:
            out.append(KEY)
        out.append(w)
    return out


def key_problems(row: Row, layout: Layout, sid: str, ja_text: str) -> list[str]:
    """A key row must keep the Japanese keys and gaps cell for cell: the key index is 10 per keyboard line."""
    ours = ["_" if c == GAP else "k" for c in cells(row.text, layout.charmap) if c < 0x8000]
    theirs = ["_" if t in ("{G:000}", chr(0x3000)) else "k"
              for t in re.findall(r"\{G:[0-9A-Fa-f]+\}|.", _JA_SKIP.sub("", ja_text))]
    if ours != theirs:
        return [f"{sid}: key row {''.join(ours)} does not match the Japanese keys and gaps {''.join(theirs)}"]
    return []


def add_centre(words: list[int], n: int) -> list[int]:
    """A CENTRE marker before every line of `words`, centring each on n full-width cells."""
    mark = CENTRE + max(0, min(n, 63))
    out = [mark]
    for w in words:
        out.append(w)
        if w == vwf.NEWLINE:
            out.append(mark)
    return out


def split_overrides(rows: list[Row], ja: Japanese) -> tuple[dict[str, Row], dict[str, Row]]:
    """({group: its row}, {id: override row}). A row on the group's first member (the id `tl-init` stubs)
    is the group's English; any other row overrides only its own id. Without a first-member row the
    first loaded row stands for the group. File order must not decide it: S08 part 9, an override in
    sys-conf.tsv (loaded before sys-dial.tsv) took the whole shared digit group and blanked every "5"."""
    by_group: dict[str, Row] = {}
    override: dict[str, Row] = {}
    known = [r for r in rows if r.id in ja.group]
    for r in known:
        g = ja.group[r.id]
        if ja.members[g][0] == r.id:
            by_group[g] = r
    for r in known:
        g = ja.group[r.id]
        if by_group.get(g) is r:
            continue
        if g in by_group:
            override[r.id] = r
        else:
            by_group[g] = r
    return by_group, override


def texts_for_build(lang: str, ja: Japanese, layout: Layout, fill: str = "none",
                    log=print) -> dict[str, str]:
    """{text id: notation} for every id a translated row covers (and, with fill="id", the rest)."""
    rows = [r for r in load(lang) if (r.text or r.speaker) and not subtitles.is_sub(r.id)]   # subtitles: the S14 overlay, not game text
    fills = [r for r in rows if r.id not in ja.group and r.id in systext.blank_slots()]   # empty children (D-030)
    for r in rows:
        if r.id not in ja.group and r not in fills:
            raise ValueError(f"{r.file}:{r.line}: unknown id {r.id}")
    by_group, override = split_overrides(rows, ja)
    out: dict[str, str] = {}

    def sysnote(r: Row, i: str) -> str:
        if ebtext.is_utf8(i):       # UTF-8 firmware text: the English as written (`{n}` = a newline byte), no cells
            return r.text
        w = system_words(r, layout, i)
        if key_item(layout, i):
            w = add_keys(w)
        return vwf.notation(add_centre(w, ja_cells(ja.text[i])) if centred(layout, i) else w)

    for g, r in by_group.items():
        dialogue = None
        if subtitles.is_sub(r.id):      # subtitles are not game text: the S14 overlay draws them
            continue
        for i in ja.members[g]:     # the rule differs per id (S wraps, L does not), so system ids are built one by one
            if ja.unwrapped(i):
                out[i] = sysnote(r, i)
            else:
                dialogue = dialogue or vwf.notation(layout.words(r))
                out[i] = dialogue
    for i, r in override.items():
        if subtitles.is_sub(i):
            continue
        out[i] = sysnote(r, i) if ja.unwrapped(i) else vwf.notation(layout.words(r))
    for r in fills:
        out[r.id] = vwf.notation(system_words(r, layout))
    if fill == "id":
        for g, ids in ja.members.items():
            if g in by_group or subtitles.is_sub(ids[0]):
                continue
            for i in ids:
                if systext.is_sys(i) and not ebtext.is_ebot(i):   # short, fits any menu: the last two id fields
                    out.setdefault(i, sysnote(Row(i, "", systext.stub(i), "", 0), i))
            if systext.is_sys(ids[0]):      # (an untranslated EBOOT text keeps the game's string)
                continue
            stub = vwf.notation(layout.words(Row(ids[0], "", f"[{ids[0]}]", "", 0)))
            for i in ids:
                out.setdefault(i, stub)
    log(f"lang: {len(by_group)} groups translated ({len(override)} overrides) -> {len(out)} texts")
    return out


# ---------------------------------------------------------------- name entry (D-007.3)

NAME_PTRS, NAME_TABLE_END = 0x08AC0658, 0x08AB272C   # 200 pointers (key index -> UTF-8 slot); the slots end here
_KEY_ROWS = (11, 12) + tuple(range(13, 49))


def name_slot_index() -> dict[int, list[int]]:
    """{NENT item: the key indices of its keys, in order}. The game numbers keys 10 per keyboard line
    (both blocks, gaps dropped, blanks at the line's end): class digits 0-9, class letters 10-19, the first
    page 20-109, the second 110-199 (research/surfaces.md "Name entry")."""
    out = {11: list(range(0, 10)), 12: list(range(10, 20))}
    for page in range(2):
        for line in range(9):
            left = 13 + 18 * page + 2 * line
            first = 20 + 90 * page + 10 * line
            out[left], out[left + 1] = list(range(first, first + 10)), []   # the right block continues the line
    return out


def name_slots(lang: str, charmap: dict[str, int]) -> list[bytes] | None:
    """The save title's UTF-8 text of each of the 200 key indices, from the NENT key rows.
    None when any key row is untranslated (the table then stays the game's)."""
    from boku4 import font

    rows = {r.id: r for r in load(lang)}
    ids = [systext.text_id("NENT", 2, k) for k in _KEY_ROWS]
    if not all(i in rows and rows[i].text for i in ids):
        return None
    glyph = {c: ch for c, (ch, _conf) in font.load_table().items()}
    back = {c: ch for ch, c in charmap.items()}
    slots = [b""] * 200
    index = name_slot_index()
    line_keys: dict[int, list[int]] = {}
    for k in _KEY_ROWS:
        line = k if k in (11, 12) or (k - 13) % 2 == 0 else k - 1     # a right block shares its line's indices
        keys = line_keys.setdefault(line, [])
        keys += [c for c in cells(rows[systext.text_id("NENT", 2, k)].text, charmap) if c != GAP and c < 0x8000]
    for line, keys in line_keys.items():
        if len(keys) > 10:
            raise ValueError(f"NENT line {line}: {len(keys)} keys, the game numbers at most 10 per line")
        for n, c in enumerate(keys):
            ch = back.get(c) or glyph.get(c, "")
            b = ch.encode("utf-8")
            if not b or len(b) > 3:
                raise ValueError(f"NENT line {line}: key cell {c:03X} has no 1-3 byte UTF-8 text ({ch!r})")
            slots[index[line][n]] = b
    return slots


def name_slot_writes(slots: list[bytes], ptrs: list[int]) -> list[tuple[int, bytes]]:
    """(vaddr, bytes) writing each key index's text where the game's pointer for that index points
    (translation data: boku4.tldata).

    Several indices share a slot (the blanks), so a shared slot must get the same text from all of them.
    A slot's room runs to the next slot (the last one to NAME_TABLE_END); text + NUL must fit."""
    by_addr: dict[int, bytes] = {}
    for n, a in enumerate(ptrs):
        if by_addr.setdefault(a, slots[n]) != slots[n]:
            raise ValueError(f"key index {n} shares the slot at {a:08X} with a different text")
    addrs = sorted(by_addr)
    out = []
    for k, a in enumerate(addrs):
        room = (addrs[k + 1] if k + 1 < len(addrs) else NAME_TABLE_END) - a
        b = by_addr[a]
        if len(b) + 1 > room:
            raise ValueError(f"slot {a:08X}: {b!r} needs {len(b) + 1} bytes, room {room}")
        out.append((a, b.ljust(room, b"\0")))
    return out


def name_ptrs(img=None) -> list[int]:
    """The game's 200 key-index pointers, read from the decrypted EBOOT (`img`, a boku4.dis image;
    default work/eboot/base.elf)."""
    import struct

    from boku4 import dis
    mem, lo, _ = img or dis._image()
    return list(struct.unpack_from("<200I", mem, NAME_PTRS - lo))
