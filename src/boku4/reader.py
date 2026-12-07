"""`boku4 render` and `boku4 reader`: look at the translation without booting the game.

render   every translated row's pages drawn by the layout mirror (vwf.draw, calibrated against
         PPSSPP by `vwf-check`) with the patched dialogue font -> work/render/<lang>/<id>-<n>.png.
         `--promote` moves rows at `checked` to `rendered`.
reader   work/reader/<lang>.html: Japanese and English side by side in file order, with status,
         comments and the rendered pages. Local only: it holds game text and font pixels.
         `--edit` serves the same page from 127.0.0.1 with editable English (boku4.readedit).
"""

from __future__ import annotations

import base64
import html
from dataclasses import replace
from pathlib import Path

import numpy as np

from boku4 import config, translation, vwf

BAND_TOP, BAND_ALPHA = 188, 0x99 / 255   # the horizontal shade (asm/shade.asm), black at the game's alpha
CROP_TOP = 180                          # the PNGs show the bottom of the screen only


def background() -> np.ndarray:
    """A neutral sky-like screen with the dialogue band (no game pixels)."""
    h, w = 272, 480
    y = np.linspace(0, 1, h)[:, None, None]
    img = (np.array([110, 150, 190]) * (1 - y) + np.array([70, 100, 80]) * y) * np.ones((h, w, 3))
    img[BAND_TOP:] *= 1 - BAND_ALPHA
    return img.astype(np.uint8)


class Renderer:
    def __init__(self, lang: str):
        from boku4.vwfcheck import dialogue_atlas

        sysdata = config.BUILD / "font" / "sysdata.bin"
        if not sysdata.is_file():
            raise FileNotFoundError(f"{sysdata} missing: run `boku4 font --inject` first")
        self.layout = translation.Layout.load(lang)
        self.atlas, self.palettes = dialogue_atlas(sysdata)
        self.bg = background()
        self.missing: list[str] = []    # characters of the last `pages` call that have no glyph (drawn as a placeholder)

    def _drawable(self, row: translation.Row) -> translation.Row:
        """`row` with every character that has no glyph replaced by `?` (a space if even that is missing),
        so a render never crashes on text lint or the build reports; the characters go to `self.missing`."""
        cm = self.layout.charmap
        self.missing = []

        def fix(text: str) -> str:
            out = []
            for m in translation._TAG.finditer(text):
                tok = m.group(0)
                if len(tok) == 1 and tok not in cm:
                    self.missing.append(tok)
                    tok = "?" if "?" in cm else " "
                out.append(tok)
            return "".join(out)

        text, speaker = fix(row.text), fix(row.speaker)
        return replace(row, text=text, speaker=speaker) if (text, speaker) != (row.text, row.speaker) else row

    def pages(self, row: translation.Row, ja: translation.Japanese | None = None) -> list[np.ndarray]:
        """The row's pages as the game gets them: system text and choices as the build words them (S08)."""
        box = self.layout.box
        row = self._drawable(row)
        if ja is not None and ja.unwrapped(row.id):
            words = translation.system_words(row, self.layout)
            box = translation.system_box(self.layout, row.id) or box
        else:
            words = self.layout.words(row)
        out = []
        for placed in vwf.pages(words + [vwf.END], self.layout.widths, box):
            out.append(vwf.draw(self.bg, placed, self.atlas, self.palettes)[CROP_TOP:])
        return out


def png(img: np.ndarray) -> bytes:
    from boku4.ppsspp import _png

    h, w = img.shape[:2]
    return _png(w, h, [np.ascontiguousarray(img[y, :, :3]).tobytes() for y in range(h)])


def run_render(lang: str, promote: bool, log=print) -> int:
    r = Renderer(lang)
    out = config.WORK / "render" / lang
    out.mkdir(parents=True, exist_ok=True)
    status = translation.load_status(lang)
    rows = translation.load(lang)
    ja = translation.Japanese.load()
    n = 0
    for row in rows:
        if not (row.text or row.speaker):
            continue
        for k, page in enumerate(r.pages(row, ja), start=1):
            (out / f"{row.id.replace(':', '_')}-{k}.png").write_bytes(png(page))
        if r.missing:
            log(f"render: {row.id}: no glyph for {' '.join(f'U+{ord(c):04X}' for c in sorted(set(r.missing)))}"
                ", drawn as a placeholder")
        n += 1
        if promote and status.get(row.id) == "checked":
            status[row.id] = "rendered"
    if promote:
        translation.write_status(lang, status, [x.id for x in rows])
    log(f"render: {n} rows -> {out}")
    return 0


def _ja_html(note: str) -> str:
    s = html.escape(note)
    s = s.replace("{n}", "<br>")
    import re
    return re.sub(r"\{p:(\d+)\}", r'<span class="pg">p \1</span>', s)


def images_html(r: Renderer, row: translation.Row, ja: translation.Japanese) -> str:
    try:
        return "".join(f'<img src="data:image/png;base64,{base64.b64encode(png(p)).decode()}">'
                       for p in r.pages(row, ja))
    except ValueError as e:
        return f'<div class="c err">{html.escape(str(e))}</div>'


def page_html(lang: str, with_images: bool = True, edit: str = "") -> str:
    """The reader page. `edit`: the editing script (readedit), which also marks each row with its raw text."""
    ja = translation.Japanese.load()
    status = translation.load_status(lang)
    rows = translation.load(lang)
    r = Renderer(lang) if with_images else None
    parts = []
    current = None
    for row in rows:
        if row.file != current:
            if current is not None:
                parts.append("</tbody></table>")
            current = row.file
            parts.append(f'<h2 id="{html.escape(row.file)}">{html.escape(row.file)}</h2><table><thead><tr>'
                         "<th>id</th><th>Japanese</th><th>English</th><th>status</th></tr></thead><tbody>")
        g = ja.group.get(row.id)
        reps = len(ja.members.get(g, [])) if g else 0
        voice = ja.voice.get(row.id, "")
        en = html.escape(translation.compose(row.speaker, row.text, r.layout.fmt if r else "{speaker}: {text}"))
        notes = "".join(f'<div class="c {k.lower()}"># {k} {html.escape(t)}</div>' for k, t in row.comments)
        imgs = images_html(r, row, ja) if r and (row.text or row.speaker) else ""
        st = status.get(row.id, "?")
        raw = f' data-id="{row.id}" data-text="{html.escape(row.text)}"' if edit else ""
        parts.append(
            f'<tr data-st="{st}"{raw}><td class="id">{row.id}<br><small>{voice}{" x" + str(reps) if reps > 1 else ""}</small></td>'
            f'<td class="ja">{_ja_html(ja.text.get(row.id, "(unknown id)"))}</td>'
            f'<td class="en"><div class="tx">{en or "<i>-</i>"}</div>{notes}<div class="im">{imgs}</div></td>'
            f'<td class="st">{st}</td></tr>')
    parts.append("</tbody></table>")
    files = sorted({x.file for x in rows})
    nav = " ".join(f'<a href="#{f}">{f.removesuffix(".tsv")}</a>' for f in files)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Reader {lang}</title>
<style>
:root {{ --bg:#fff; --fg:#222; --mut:#777; --line:#ddd; --acc:#2a6; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#16181b; --fg:#ddd; --mut:#999; --line:#333; --acc:#5c9; }} }}
body {{ background:var(--bg); color:var(--fg); font:14px/1.45 system-ui, sans-serif; margin:0 16px; }}
header {{ position:sticky; top:0; background:var(--bg); padding:8px 0; border-bottom:1px solid var(--line); }}
nav a {{ margin-right:6px; color:var(--acc); }}
table {{ border-collapse:collapse; width:100%; table-layout:fixed; }}
td, th {{ border-bottom:1px solid var(--line); padding:6px; vertical-align:top; text-align:left; }}
th:nth-child(1) {{ width:9em; }} th:nth-child(4) {{ width:6em; }}
.id {{ font-family:ui-monospace, monospace; font-size:12px; }} small {{ color:var(--mut); }}
.pg {{ display:inline-block; font-size:11px; color:var(--mut); border:1px solid var(--line); padding:0 3px; margin:0 3px; }}
.c {{ color:var(--mut); font-size:12px; }} .c.unsure, .c.err {{ color:#c63; }}
img {{ display:block; max-width:100%; image-rendering:pixelated; margin-top:4px; }}
textarea {{ width:100%; font:inherit; background:var(--bg); color:var(--fg); }}
.ed button {{ margin:2px 4px 2px 0; }} .pb {{ color:#c63; font-size:12px; }}
</style></head><body><header><b>Reader: {lang}</b> &middot; local only, never commit &middot;
<input id="q" placeholder="filter id or text"> <select id="s"><option value="">any status</option>
{''.join(f'<option>{s}</option>' for s in translation.STATUSES)}</select><nav>{nav}</nav></header>
{''.join(parts)}
<script>
const q = document.getElementById('q'), s = document.getElementById('s');
function f() {{ const t = q.value.toLowerCase(), st = s.value;
  for (const tr of document.querySelectorAll('tbody tr'))
    tr.hidden = (t && !tr.textContent.toLowerCase().includes(t)) || (st && tr.dataset.st !== st); }}
q.oninput = f; s.onchange = f;
</script>{edit}</body></html>"""


def run_reader(lang: str, with_images: bool = True, log=print) -> int:
    page = page_html(lang, with_images)
    rows = translation.load(lang)
    out = config.WORK / "reader" / f"{lang}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    log(f"reader: {len(rows)} rows -> {out}")
    return 0
