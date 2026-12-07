"""`boku4 joke-review`: write work/joke-review.html, a local page for the owner to rule on joke findings.

Input: docs/archive/reviews/j1-r*.tsv (id file inv kind verdict joke_ja current options recommend reason).
The Japanese is joined in at run time from work/text/ja.tsv, so the page stays in gitignored work/.
"""

from __future__ import annotations

import csv
import glob
import html
import re
from collections import Counter
from pathlib import Path

from boku4 import config, translation

COLS = ["id", "file", "inv", "kind", "verdict", "joke_ja", "current", "options", "recommend", "reason"]
RULING = ("flattened", "lost")


def split_options(s: str) -> list[tuple[str, str]]:
    """`gloss: a || pun: b` -> [("gloss", "a"), ("pun", "b")] (at most 3; a part with no known prefix has kind '')."""
    out = []
    for part in s.split(" || "):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"(gloss|pun|rename):\s*(.*)$", part, re.S)
        out.append((m.group(1), m.group(2)) if m else ("", part))
    return out[:3]


def recommended(s: str) -> int:
    m = re.match(r"\s*(\d)", s)
    return int(m.group(1)) if m else 0


def read_reviews(pattern: str) -> list[dict[str, str]]:
    rows = []
    for p in sorted(glob.glob(pattern)):
        with open(p, encoding="utf-8", newline="") as f:
            rd = csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
            next(rd, None)
            for rec in rd:
                if not rec or not rec[0].strip() or rec[0].startswith("#"):
                    continue
                rec = (rec + [""] * len(COLS))[:len(COLS)]
                rows.append(dict(zip(COLS, rec)))
    return rows


def _e(s: str) -> str:
    return html.escape(s, quote=True)


def _ja_text(path: Path) -> dict[str, str]:
    out = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines()[1:]:
            f = line.split("\t")
            if len(f) >= 4:
                out[f[0]] = f[3]
    return out


CSS = """
:root{--bg:#fafaf7;--fg:#222;--mut:#666;--card:#fff;--bd:#d8d8d0;--acc:#1f6feb;--ja:#7a2e00}
@media (prefers-color-scheme:dark){:root{--bg:#16181c;--fg:#e4e4e0;--mut:#9a9a94;--card:#1f2226;--bd:#3a3e44;--acc:#6aa5ff;--ja:#f0b888}}
*{box-sizing:border-box}body{margin:0 auto;max-width:60rem;padding:1rem;background:var(--bg);color:var(--fg);font:16px/1.45 system-ui,sans-serif}
h1,h2{line-height:1.2}.card{background:var(--card);border:1px solid var(--bd);border-radius:8px;padding:.8rem;margin:.8rem 0}
.meta{color:var(--mut);font-size:.85rem}.ja{color:var(--ja);white-space:pre-wrap;overflow-wrap:anywhere}
.en{white-space:pre-wrap;overflow-wrap:anywhere;border-left:3px solid var(--bd);padding-left:.5rem;margin:.3rem 0}
label{display:block;margin:.25rem 0;overflow-wrap:anywhere}textarea{width:100%;min-height:3rem;background:var(--bg);color:var(--fg);border:1px solid var(--bd)}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:var(--card);border:1px solid var(--bd);padding:.6rem}
table{border-collapse:collapse;width:100%;font-size:.85rem}td,th{border:1px solid var(--bd);padding:.3rem;vertical-align:top;overflow-wrap:anywhere;text-align:left}
details{overflow-x:auto}button{font:inherit;padding:.5rem 1rem;background:var(--acc);color:#fff;border:0;border-radius:6px}.tag{font-weight:600}
"""

JS = r"""
const KEY='joke-review-v1';let st={};
try{st=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){}
function save(){try{localStorage.setItem(KEY,JSON.stringify(st))}catch(e){}}
document.querySelectorAll('[data-k]').forEach(el=>{
  const k=el.dataset.k;
  if(k in st){if(el.type==='radio'){el.checked=(st[k]===el.value)}else if(el.type==='checkbox'){el.checked=!!st[k]}else{el.value=st[k]}}
  el.addEventListener('change',()=>{st[k]=el.type==='checkbox'?el.checked:el.value;save()});
  el.addEventListener('input',()=>{if(el.tagName==='TEXTAREA'){st[k]=el.value;save()}});
});
document.getElementById('copy').addEventListener('click',()=>{
  const lines=[];
  document.querySelectorAll('.card[data-id]').forEach(c=>{
    const id=c.dataset.id,r=c.querySelector('input[type=radio]:checked');
    const note=c.querySelector('textarea').value.trim().replace(/\s+/g,' ');
    lines.push(id+': '+(r?r.value:'keep')+(note?' | '+note:''));
  });
  document.querySelectorAll('input.lock').forEach(c=>lines.push('lock '+c.dataset.term+': '+(c.checked?'yes':'no')));
  const out=document.getElementById('out');out.style.display='block';out.value=lines.join('\n');out.select();
  try{navigator.clipboard.writeText(out.value).catch(()=>{try{document.execCommand('copy')}catch(e){}})}
  catch(e){try{document.execCommand('copy')}catch(e2){}}
});
"""


def build_page(reviews: list[dict[str, str]], ja: dict[str, str], en_rows: dict[str, translation.Row],
               extra: str = "") -> str:
    verdicts = Counter(r["verdict"] for r in reviews)
    kinds = Counter(r["kind"] for r in reviews)
    out = ["<!doctype html><html lang=en><meta charset=utf-8>"
           "<meta name=viewport content='width=device-width,initial-scale=1'>"
           f"<title>Joke review</title><style>{CSS}</style><body><h1>Joke review</h1>"]
    if extra.strip():
        out.append(f"<h2>Other questions</h2><pre>{_e(extra)}</pre>")
    out.append("<h2>Summary</h2><p>" + _e(
        f"{len(reviews)} rows. By verdict: " + ", ".join(f"{k} {v}" for k, v in sorted(verdicts.items())) +
        ". By kind: " + ", ".join(f"{k or '?'} {v}" for k, v in sorted(kinds.items())) + ".") + "</p>")
    locks = [r for r in reviews if r["kind"] == "lock"]
    cards = [r for r in reviews if r["kind"] != "lock" and (r["verdict"] in RULING or split_options(r["options"]))]
    shown = {id(r) for r in cards} | {id(r) for r in locks}
    rest = [r for r in reviews if id(r) not in shown]
    out.append(f"<h2>Needs a ruling ({len(cards)})</h2>")
    for n, r in enumerate(cards):
        i = r["id"]
        row = en_rows.get(i)
        cur = (translation.compose(row.speaker, row.text, "{speaker}: {text}") if row and row.speaker
               else row.text if row else r["current"])
        rec = recommended(r["recommend"])
        radios = []
        for k, (kind, text) in enumerate(split_options(r["options"]), 1):
            mark = " (recommended)" if k == rec else ""
            radios.append(f"<label><input type=radio data-k='r{n}' name='r{n}' value='option {k}'"
                          f"{' checked' if k == rec else ''}> <span class=tag>{k}. {_e(kind)}</span> "
                          f"{_e(text)}{mark}</label>")
        radios.append(f"<label><input type=radio data-k='r{n}' name='r{n}' value='keep'"
                      f"{'' if rec else ' checked'}> keep as is</label>")
        out.append(f"<div class=card data-id='{_e(i)}'><div class=meta>{_e(i)} &middot; {_e(r['file'])} &middot; "
                   f"{_e(r['kind'])} &middot; <b>{_e(r['verdict'])}</b></div>"
                   f"<div class=ja>{_e(ja.get(i, '(no Japanese)'))}</div>"
                   f"<p><b>Joke:</b> {_e(r['joke_ja'])}</p><p class=meta>{_e(r['reason'])}</p>"
                   f"<div class=en>{_e(cur)}</div>{''.join(radios)}"
                   f"<textarea data-k='n{n}' placeholder='notes'></textarea></div>")
    out.append(f"<h2>Proposed joke-name locks ({len(locks)})</h2>")
    for n, r in enumerate(locks):
        out.append(f"<div class=card><label><input type=checkbox class=lock data-k='l{n}' "
                   f"data-term='{_e(r['current'])}' checked> <b>{_e(r['current'])}</b></label>"
                   f"<div class=meta>ids: {_e(r['reason'])}</div></div>")
    out.append(f"<details><summary>Rows kept or adapted ({len(rest)})</summary><table>"
               "<tr><th>id<th>verdict<th>Japanese<th>English<th>reason</tr>")
    for r in rest:
        row = en_rows.get(r["id"])
        out.append(f"<tr><td>{_e(r['id'])}<td>{_e(r['verdict'])}<td class=ja>{_e(ja.get(r['id'], ''))}"
                   f"<td>{_e(row.text if row else r['current'])}<td>{_e(r['reason'])}</tr>")
    out.append("</table></details><h2>Rulings</h2><button id=copy type=button>Copy rulings</button>"
               "<textarea id=out style='display:none;min-height:12rem'></textarea>")
    out.append(f"<script>{JS}</script></body></html>")
    return "".join(out)


def run(lang: str = "en", reviews: str | None = None, extra: str | None = None, log=print) -> int:
    pattern = reviews or str(config.ASSETS / "docs" / "archive" / "reviews" / "j1-r*.tsv")
    recs = read_reviews(pattern)
    if not recs:
        log(f"no review rows match {pattern}")
        return 1
    ja = _ja_text(config.WORK / "text" / "ja.tsv")
    en_rows = {r.id: r for r in translation.load(lang)}
    text = Path(extra).read_text(encoding="utf-8") if extra else ""
    out = config.WORK / "joke-review.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_page(recs, ja, en_rows, text), encoding="utf-8")
    log(f"wrote {out} ({len(recs)} rows)")
    return 0
