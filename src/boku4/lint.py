"""`boku4 lint`: check the translation tables against the local Japanese (docs/translation-format.md).

Per row: known id, one default row per Japanese group, status, encodable text, pixel fit and page
count, effects kept (or a `# EFFECT` note), possible added content, locked wording.
Per surface (research/surfaces.tsv): which translation files cover it, or why none do yet.
Messages name ids only; Japanese text is never printed or written.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path

from boku4 import config, ebtext, subtitles, systext, textcodec, translation, vwf

SUB_MAX_ROWS = 2


def subtitle_problems(r: "translation.Row", layout) -> list[str]:
    """A subtitle is one cue on screen: no page breaks, at most two rows (a credit: one), wrapped as the
    overlay wraps them (`subtitles.words`). The speaker column is for translators only; the overlay draws
    just the text."""
    if translation.PAGE_SEP in r.text:
        return ["a subtitle has no pages: split it into two cues instead of ` // `"]
    credit = r.id in _credit_ids()
    try:
        words = subtitles.words(r.text, layout, credit)
    except ValueError as e:
        return [str(e)]
    max_px, max_rows = (subtitles.CREDIT_MAX_PX, 1) if credit else (layout.box.max_width, SUB_MAX_ROWS)
    box = replace(layout.box, x=0, lines_per_page=99)
    placed = vwf.pages(words + [vwf.END], layout.widths, box)
    rows = len({y for page in placed for _, _, y in page})
    what = "a credit caption takes one row (D-041.2)" if credit else f"a subtitle takes at most {max_rows} rows"
    return [f"{rows} rows: {what} of {max_px} px"] if rows > max_rows else []


def _credit_ids() -> set[str]:
    return {c.id for c in subtitles.cues() if c.kind == "credit"}

SURFACES = config.REPO / "research" / "surfaces.tsv"
TEXT_KINDS = ("glyph", "utf8", "sjis")
# surfaces whose lines live in translation/<lang>/day*.tsv + any.tsv (ids map:event:pair)
EVENT_SURFACES = {"map dialogue": "map ids", "system events": "SYS14 ids"}
ADDED_RATIO = 5.0        # English chars per Japanese cell above which a line is flagged
ADDED_MIN_CHARS = 60
DASHES = re.compile("[\u2014\u2013]")   # em and en dash (D-014)
# D-042.2: translator comments must not quote the Japanese in romaji. A romaji word: Hepburn syllables only,
# lowercase (capitalised words are names), not a word of the language's own text. Hyphenated = one word.
_SYL = (r"(?:kk|ss|tt|pp|cch)?(?:[kgsztdnhbpmyrwfjv]?y?(?:aa|ii|uu|ee|oo|ou|ei|a|i|u|e|o)|shi|chi|tsu"
        r"|sh[aueo]|ch[aueo]|j[aueo]|n(?![aiueoy]))")
_ROMAJI = re.compile(rf"(?:{_SYL})+")
_WORD = re.compile(r"[A-Za-z]+(?:-[A-Za-z]+)*|[^A-Za-z\s]+")
ROMAJI_RUN = 2           # this many romaji words in a row (commas and quotes between them) is a quote


def romaji_runs(comment: str, vocab: set[str]) -> list[str]:
    """Runs of ROMAJI_RUN or more romaji words in one comment (D-042.2)."""
    def is_romaji(t: str) -> bool:
        return (t.islower() and len(t) >= 2 and t not in vocab
                and all(_ROMAJI.fullmatch(part) for part in t.split("-")))
    runs, cur = [], []
    for t in _WORD.findall(comment) + ["."]:
        if t[0].isalpha() and is_romaji(t):
            cur.append(t)
        elif t[0].isalpha() or not re.fullmatch(r"[,'\"]+", t):   # an English word or a stop ends a run
            if len(cur) >= ROMAJI_RUN:
                runs.append(" ".join(cur))
            cur = []
    return runs


def romaji_problems(lang: str) -> list[str]:
    """`file:line: ...` for every comment line holding a romaji run (D-042.2). The vocabulary is every word
    of the language's own text columns."""
    files = translation.text_files(lang)
    vocab: set[str] = set()
    for p in files:
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.startswith("#"):
                vocab.update(w.lower() for w in re.findall(r"[A-Za-z]+", line.partition("\t")[2]))
    out = []
    for p in files:
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), start=1):
            if line.startswith("#") and (runs := romaji_runs(line[1:], vocab)):
                out.append(f"{p.name}:{n}: romaji in a comment (D-042.2): describe it in English ({runs[0]!r})")
    return out


EXTRA_PAGES = 2          # English pages allowed beyond the Japanese page count before a warning


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    info: list[str] = field(default_factory=list)

    def err(self, m: str) -> None:
        self.errors.append(m)

    def warn(self, m: str) -> None:
        self.warnings.append(m)


def _where(r: translation.Row) -> str:
    return f"{r.file}:{r.line} {r.id}"


def _ja_pages(notation: str) -> int:
    return notation.count("{p:") + 1


def page_break_problems(r: translation.Row, jtext: str, layout: translation.Layout) -> list[str]:
    """Forced ` // ` breaks beyond the Japanese `{p}` codes (S10 review habit). Wrong only when the English fits
    the Japanese page count without them; a row that overflows anyway may keep a break at a sentence end instead
    of the wrap's own split. Fewer breaks (merged pages) are fine: English page times come from length
    (asm/pagetime.asm), not from the Japanese N."""
    forced, ja_p = r.text.count(translation.PAGE_SEP), jtext.count("{p:")
    if forced > ja_p:
        flat = replace(r, text=r.text.replace(translation.PAGE_SEP, " "))
        need = len(vwf.pages(layout.words(flat) + [vwf.END], layout.widths, layout.box))
        if need <= ja_p + 1:
            return [f"{forced} ` // ` for {ja_p} Japanese page breaks, and the English fits {ja_p + 1} page(s) "
                    "without them: drop the extra breaks"]
    return []


def _ja_cells(notation: str) -> int:
    return len(re.sub(r"\{[^}]*\}", "", notation)) + len(re.findall(r"\{G:[0-9A-Fa-f]+\}", notation))


_KANJI_DIGIT = {c: i for i, c in enumerate("\u3007\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d")}
_KANJI_UNIT = {"\u5341": 10, "\u767e": 100, "\u5343": 1000}
_KANJI_BIG = {"\u4e07": 10_000}
_KANJI_RUN = re.compile("[" + "".join(_KANJI_DIGIT) + "".join(_KANJI_UNIT) + "".join(_KANJI_BIG) + "]+")


def _kanji_number(run: str) -> str:
    """A run of kanji numerals as digits: positional (\u4e94\u3007 = 50) when it has no unit, else classic
    (\u4e8c\u5341\u56db = 24, \u4e8c\u767e\u4e94\u5341 = 250; a bare unit counts 1, \u5341\u56db = 14)."""
    if not any(c in _KANJI_UNIT or c in _KANJI_BIG for c in run):
        return "".join(str(_KANJI_DIGIT[c]) for c in run)
    total = part = cur = 0
    for c in run:
        if c in _KANJI_DIGIT:
            cur = _KANJI_DIGIT[c]
        elif c in _KANJI_UNIT:
            part += (cur or 1) * _KANJI_UNIT[c]
            cur = 0
        else:  # \u4e07 (ten thousand)
            total += (part + cur or 1) * _KANJI_BIG[c]
            part = cur = 0
    return str(total + part + cur)


def _digits(s: str, kanji: bool = False) -> Counter:
    """The numbers in `s` (full-width digits folded). `kanji`: Japanese text, whose kanji numerals count too."""
    s = unicodedata.normalize("NFKC", s)
    found = re.findall(r"\d+", s)
    if kanji:
        found += [_kanji_number(m) for m in _KANJI_RUN.findall(s)]
    return Counter(found)


def check_rows(lang: str, ja: translation.Japanese, layout: translation.Layout, rep: Report,
               rows: list[translation.Row] | None = None, only: set[str] | None = None) -> dict:
    """Lint the rows (default: the language's files). `only`: check just these ids (the editable reader's
    per-line lint), measured against `rows` as given, and skip the whole-file checks."""
    rows = translation.load(lang) if rows is None else rows
    status = translation.load_status(lang)
    locked = translation.load_locked(lang)
    seen: set[str] = set()
    stats = Counter()
    own = {r.id for r in rows if r.text or r.speaker}   # ids whose English comes from their own row
    by_group, _ = translation.split_overrides([r for r in rows if r.id in own], ja)   # as the build splits them
    defaults: dict[str, str] = {g: r.id for g, r in by_group.items()}
    for r in rows:
        w = _where(r)
        if r.id in seen:
            rep.err(f"{w}: duplicate id")
            continue
        seen.add(r.id)
        if only is not None and r.id not in only:
            if r.id in ja.group:
                defaults.setdefault(ja.group[r.id], r.id)
            continue
        if r.id not in ja.group and r.id in systext.blank_slots():
            # an empty child the English fills (D-030): no Japanese to compare, so it must say why it exists
            if translation.load_status(lang).get(r.id) not in translation.STATUSES:
                rep.err(f"{w}: status missing (status.tsv)")
            if not {k for k, _ in r.comments} & {"NOTE", "EFFECT"}:
                rep.err(f"{w}: fills an empty slot: needs a # NOTE or # EFFECT saying why")
            try:
                for m in translation.system_fit(r, layout)[1]:
                    rep.err(f"{w}: {m}")
            except ValueError as e:
                rep.err(f"{w}: {e}")
            stats["translated"] += 1
            stats["fills"] += 1
            stats["unsure"] += "UNSURE" in {k for k, _ in r.comments}
            continue
        if r.id not in ja.group:
            rep.err(f"{w}: unknown id (not in work/text/ja.tsv)")
            continue
        g = ja.group[r.id]
        if g not in defaults:
            defaults[g] = r.id                          # an empty row: the group has no English yet
        elif defaults[g] != r.id and r.id in own:
            stats["overrides"] += 1
            rep.info.append(f"{w}: overrides {defaults[g]} for this id only")
        st = status.get(r.id)
        if st not in translation.STATUSES:
            rep.err(f"{w}: status {st!r} (status.tsv) is not one of {', '.join(translation.STATUSES)}")
        filled = bool(r.text or r.speaker)
        if not filled:
            stats["undrafted"] += 1
            if st not in (None, "undrafted"):
                rep.err(f"{w}: status {st} but no text")
            continue
        stats["translated"] += 1
        if st == "undrafted":
            rep.warn(f"{w}: has text but status undrafted")
        if r.id in locked and locked[r.id][0] != r.digest():
            rep.err(f"{w}: locked wording changed ({locked[r.id][1] or 'no ruling named'})")
        kinds = {k for k, _ in r.comments}
        stats["unsure"] += "UNSURE" in kinds
        if DASHES.search(r.speaker + r.text) and "DASH" not in kinds:
            rep.warn(f"{w}: em or en dash in the English (D-014): use a comma, full stop, colon or `...`, "
                     "or add a `# DASH` note")
        jtext = ja.text[r.id]
        # the ids this row's English reaches: an override only its own; the group's row every member
        # without a row of its own (translation.texts_for_build)
        reach = ([r.id] if defaults[g] != r.id
                 else [i for i in ja.members[g] if i == r.id or i not in own])
        if systext.is_sys(r.id):
            _check_system(r, w, jtext, ja, layout, kinds, rep, reach)
            continue
        if subtitles.is_sub(r.id):
            for m in subtitle_problems(r, layout):
                rep.err(f"{w}: {m}")
            continue
        if r.id in ja.choice:
            _check_system(r, w, jtext, ja, layout, kinds, rep, reach)
            if r.text.count("{n}") != jtext.count("{n}"):
                rep.err(f"{w}: a choice list needs {jtext.count('{n}') + 1} rows (prompt rows, then one per option)")
            for m in translation.choice_problems(r, layout):
                rep.err(f"{w}: {m}")
            continue
        # encodable and fit
        try:
            words = layout.words(r)
        except ValueError as e:
            rep.err(f"{w}: {e}")
            continue
        placed = vwf.pages(words + [vwf.END], layout.widths, layout.box)
        right = layout.box.x + layout.box.max_width
        for p in placed:
            if p and max(x + layout.widths.advance(c, layout.box.fixed_advance) for c, x, _ in p) > right + 2:
                rep.err(f"{w}: a row runs past the box")
                break
        cells = translation.cells(translation.compose(r.speaker, r.text, layout.fmt), layout.charmap)
        space = layout.charmap[" "]
        longest = max((len(x) for x in _split(cells, space)), default=0)
        if any(vwf.measure(x, layout.widths, layout.box) > layout.box.max_width for x in _split(cells, space)):
            rep.warn(f"{w}: a word is wider than the box and was split ({longest} cells)")
        if len(placed) > _ja_pages(jtext) + EXTRA_PAGES:
            rep.warn(f"{w}: {len(placed)} English pages for {_ja_pages(jtext)} Japanese")
        for m in page_break_problems(r, jtext, layout):
            stats["page breaks"] += 1
            rep.warn(f"{w}: {m}")
        # effects
        if Counter(textcodec.effects(jtext)) != Counter(textcodec.effects(r.text)) and "EFFECT" not in kinds:
            rep.err(f"{w}: effects differ from the Japanese ({' '.join(textcodec.effects(jtext)) or 'none'})"
                    " and no # EFFECT note")
        # added content (heuristics)
        n_ja = max(_ja_cells(jtext), 1)
        n_en = len(r.text)
        if n_en >= ADDED_MIN_CHARS and n_en / n_ja > ADDED_RATIO and "NOTE" not in kinds:
            rep.warn(f"{w}: {n_en} chars for {n_ja} Japanese cells: check for added content")
        extra = _digits(r.text) - _digits(jtext, kanji=True)
        if extra:
            rep.warn(f"{w}: numbers not in the Japanese: {' '.join(sorted(extra))}")
    if only is not None:
        names = Report()
        check_joke_names(lang, rows, names)
        rep.errors += [e for e in names.errors if any(f" {i}:" in e for i in only)]
        return stats
    missing = [g for g in ja.members if g not in defaults]
    if missing:
        rep.err(f"{len(missing)} Japanese groups have no row (run `boku4 tl-init`)")
    for i in status:
        if i not in seen:
            rep.err(f"status.tsv: {i} has no row")
    for i in locked:
        if i not in seen:
            rep.err(f"locked.tsv: {i} has no row")
    check_joke_names(lang, rows, rep)
    for m in romaji_problems(lang):
        rep.warn(m)
    stats["groups"] = len(ja.members)
    return stats


def check_joke_names(lang: str, rows: list[translation.Row], rep: Report) -> None:
    """Name-level locks (joke-names.tsv): every listed row's English must still contain the joke name."""
    by_id = {r.id: r for r in rows}
    for term, items, ruling in translation.load_joke_names(lang):
        for item in items:
            ids = translation.expand_ids(item, list(by_id))
            if not ids:
                rep.err(f"joke-names.tsv: {item} has no row (term {term!r})")
            for i in ids:
                if term.lower() not in by_id[i].text.replace(translation.PAGE_SEP, " ").lower():
                    rep.err(f"{_where(by_id[i])}: joke name {term!r} missing ({ruling or 'no ruling named'})")


def _check_system(r: translation.Row, w: str, jtext: str, ja: translation.Japanese,
                  layout: translation.Layout, kinds: set[str], rep: Report, reach: list[str]) -> None:
    """A system row (research/surfaces.md, S08): encodable, effects kept, and nothing that would change a list.
    No dialogue wrap or pages. The English reaches every id in `reach`, so a line-list member forbids `{n}`."""
    if ebtext.is_ebot(r.id):
        _check_ebot(r, w, jtext, layout, rep)
        return
    for i in reach:                         # each id the English reaches has its own fit
        if not systext.is_sys(i) and i != r.id:
            continue
        try:
            _, problems = translation.system_fit(r, layout, i)
        except ValueError as e:
            rep.err(f"{w}: {e}")
            return
        for m in problems:
            rep.err(f"{w}: {m}")
        if translation.key_item(layout, i):
            for m in translation.key_problems(r, layout, i, ja.text[i]):
                rep.err(f"{w}: {m}")
    if translation.PAGE_SEP in r.text or "{p:" in r.text:
        rep.err(f"{w}: page breaks do not exist in system text")
    if "{n}" in r.text and any(systext.is_sys(i) and systext.shape_of(i) != "S" for i in reach):
        rep.err(f"{w}: {{n}} in a line-list item (its item count is fixed)")
    if Counter(textcodec.effects(jtext)) != Counter(textcodec.effects(r.text)) and "EFFECT" not in kinds:
        rep.err(f"{w}: effects differ from the Japanese ({' '.join(textcodec.effects(jtext)) or 'none'})"
                " and no # EFFECT note")


def _check_ebot(r: translation.Row, w: str, jtext: str, layout: translation.Layout, rep: Report) -> None:
    """An EBOOT text (boku4.ebtext): UTF-8 byte budget and printf specifiers, or the glyph Yes/No word budget."""
    try:
        it = ebtext.by_id().get(r.id)
    except (OSError, ValueError) as e:
        rep.warn(f"{w}: EBOOT image unreadable ({e}): budget not checked")
        return
    if it is None:
        rep.err(f"{w}: no such EBOOT text")
        return
    words = None
    if it.kind == "glyph":
        try:
            words = translation.cells(r.text, layout.charmap)
        except ValueError as e:
            rep.err(f"{w}: {e}")
            return
    for m in ebtext.check_row(it, jtext, r.text, words):
        rep.err(f"{w}: {m}")


def _split(cells: list[int], space: int) -> list[list[int]]:
    out, cur = [], []
    for c in cells:
        if c == space or c >= 0x8000:
            if cur:
                out.append(cur)
            cur = []
        else:
            cur.append(c)
    if cur:
        out.append(cur)
    return out


def surfaces(path: Path = SURFACES) -> list[dict[str, str]]:
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")]
    head = lines[0].split("\t")
    return [dict(zip(head, ln.split("\t"))) for ln in lines[1:]]


def check_surfaces(ja: translation.Japanese, rep: Report) -> list[str]:
    """One line per text surface: covered by which files, or pending in which sprint."""
    out = []
    sys_ids = sum(1 for i in ja.group if i.startswith("SYS14:"))
    sys_codes: dict[str, list[str]] = {}
    for sf in systext.SURFACES:
        sys_codes.setdefault(sf.row, []).append(sf.code)
    eb_rows = {name: [k for k in kids] for name, kids in ebtext.ROWS.items()}
    for s in surfaces():
        name = s["surface"]
        if s["kind"] not in TEXT_KINDS:
            continue
        if name in eb_rows:
            n = sum(1 for i in ja.group if ebtext.is_ebot(i) and int(i.split(":")[1]) in eb_rows[name])
            state = f"checked: translation/<lang>/sys-ebot.tsv ({ebtext.CODE}, {n} texts)"
        elif name in sys_codes:
            n = sum(1 for i in ja.group if i.split(":", 1)[0] in sys_codes[name])
            state = f"checked: translation/<lang>/sys-*.tsv ({' '.join(sys_codes[name])}, {n} texts)"
        elif name in EVENT_SURFACES:
            n = sys_ids if name == "system events" else len(ja.group) - sys_ids - sum(map(systext.is_sys, ja.group))
            state = f"checked: translation/<lang>/day*.tsv, any.tsv ({EVENT_SURFACES[name]}, {n} texts)"
        elif s["notes"].startswith("never shown"):
            state = f"never shown, not translated ({s['sprint']})"
        elif "replace" in s["path_out"] or "engineering" in s["notes"]:
            state = f"engineering, not translated ({s['sprint']})"
        else:
            state = f"pending: no translation file yet ({s['sprint']})"
        out.append(f"{name}: {state}")
    return out


def stats_lines(lang: str) -> list[str]:
    """`lint --stats`: status counts, dash rows, and comment-kind counts (needs no Japanese)."""
    rows = translation.load(lang)
    status = translation.load_status(lang)
    by_status = Counter(status.get(r.id, "undrafted") for r in rows)
    dashed = [r for r in rows if DASHES.search(r.speaker + r.text)]
    undashed = [r for r in dashed if "DASH" not in {k for k, _ in r.comments}]
    kinds = Counter(k for r in rows for k in {k for k, _ in r.comments})
    jn = translation.load_joke_names(lang)
    jrows = {i for _, items, _ in jn for it in items for i in translation.expand_ids(it, [r.id for r in rows])}
    return ["status: " + ", ".join(f"{s} {by_status[s]}" for s in translation.STATUSES),
            f"dash rows: {len(dashed)} with an em or en dash, {len(undashed)} without `# DASH`",
            "comments (rows): " + ", ".join(f"{k} {kinds[k]}" for k in ("UNSURE", "JOKE", "DASH", "NOTE")),
            f"joke-name locks: {len(jn)} terms, {len(jrows)} rows",
            f"romaji comment lines (D-042.2): {len(romaji_problems(lang))}"]


def run(lang: str, verbose: bool = False, show_stats: bool = False) -> int:
    ja = translation.Japanese.load()
    rep = Report()
    stats = check_rows(lang, ja, translation.Layout.load(lang), rep)
    for m in subtitles.slot_problems(subtitles.cues()):
        rep.err(f"movie-cues.tsv: {m}")
    surf = check_surfaces(ja, rep)
    for m in rep.errors:
        print(f"ERROR {m}")
    for m in rep.warnings:
        print(f"warn  {m}")
    if verbose:
        for m in rep.info:
            print(f"info  {m}")
    print("surfaces:")
    for line in surf:
        print(f"  {line}")
    print(f"lint {lang}: {stats['translated']} translated, {stats['undrafted']} undrafted, "
          f"{stats['groups']} Japanese groups, {stats['overrides']} overrides, {stats['unsure']} unsure; "
          f"{len(rep.errors)} errors, {len(rep.warnings)} warnings")
    if show_stats:
        for line in stats_lines(lang):
            print(line)
    return 1 if rep.errors else 0
