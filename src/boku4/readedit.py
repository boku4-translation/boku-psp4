"""`boku4 reader --edit`: the reader page served from 127.0.0.1 with editable English (S15).

Each English cell gets an Edit button: a text box with a live preview (the rendered pages, as `render`
draws them) and that row's lint. Save writes the row back into `translation/<lang>/*.tsv` through
`boku4.edits` (only the text line changes) and resets its status to `drafted`. A row in `locked.tsv`, a row
with a `# JOKE` note, or one named in `joke-names.tsv` asks for confirmation first. "Export my changes"
downloads an edits file of every row changed since the server started, for `boku4 apply-edits` or the
patcher's `--translation` (docs/translation-format.md "Editing in the reader, and edits files").

Local only: the page holds game text and font pixels. The server answers only on 127.0.0.1, only to a
Host header of 127.0.0.1 or localhost, and takes only JSON posts (no form can post to it from a web page).
"""

from __future__ import annotations

import html
import json
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from boku4 import config, edits, lint, reader, translation

PORT = 8765

SCRIPT = """<script>
const hd = document.querySelector('header');
hd.insertAdjacentHTML('beforeend', ' &middot; <a href="/export" id="ex">Export my changes</a> <span id="n"></span>');
async function post(url, body) {
  const r = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
  return r.json();
}
function esc(s) { const d = document.createElement('div'); d.textContent = s; return d.innerHTML; }
for (const tr of document.querySelectorAll('tr[data-id]')) {
  const td = tr.querySelector('.en'), b = document.createElement('button');
  b.textContent = 'Edit'; td.prepend(b);
  b.onclick = () => {
    if (td.querySelector('.ed')) return;
    const ed = document.createElement('div'); ed.className = 'ed';
    ed.innerHTML = '<textarea rows="3"></textarea><button class="sv">Save</button><button class="cx">Cancel</button>'
                 + '<div class="pb"></div><div class="pv"></div>';
    td.append(ed);
    const ta = ed.querySelector('textarea'); ta.value = tr.dataset.text; ta.focus();
    let t = 0;
    const show = async () => {
      const r = await post('/preview', {id: tr.dataset.id, text: ta.value});
      ed.querySelector('.pb').innerHTML = r.problems.map(esc).join('<br>');
      ed.querySelector('.pv').innerHTML = r.images;
    };
    ta.oninput = () => { clearTimeout(t); t = setTimeout(show, 400); };
    show();
    ed.querySelector('.cx').onclick = () => ed.remove();
    ed.querySelector('.sv').onclick = async () => {
      let r = await post('/save', {id: tr.dataset.id, text: ta.value, confirmed: false});
      if (r.confirm) {
        if (!confirm(r.confirm + '\\n\\nSave anyway?')) return;
        r = await post('/save', {id: tr.dataset.id, text: ta.value, confirmed: true});
      }
      if (r.error) { alert(r.error); return; }
      tr.dataset.text = ta.value; tr.dataset.st = r.status;
      tr.querySelector('.st').textContent = r.status;
      td.querySelector('.tx').innerHTML = r.html; td.querySelector('.im').innerHTML = r.images;
      document.getElementById('n').textContent = r.changed + ' changed';
      ed.remove();
    };
  };
}
</script>"""


class Editor:
    """The server's state and actions, apart from HTTP (tested directly)."""

    def __init__(self, lang: str, with_images: bool = True):
        self.lang = lang
        self.ja = translation.Japanese.load()
        self.layout = translation.Layout.load(lang)
        self.renderer = reader.Renderer(lang) if with_images else None
        self.start = {r.id: r.text for r in translation.load(lang)}

    def _rows(self) -> list[translation.Row]:
        return translation.load(self.lang)

    def _row(self, rows: list[translation.Row], rid: str) -> translation.Row:
        for r in rows:
            if r.id == rid:
                return r
        raise KeyError(rid)

    def problems(self, rows: list[translation.Row], rid: str) -> list[str]:
        rep = lint.Report()
        try:
            lint.check_rows(self.lang, self.ja, self.layout, rep, rows=rows, only={rid})
        except Exception as e:      # a half-typed tag must not break the preview
            return [f"error: {e}"]
        return [f"error: {m.split(': ', 1)[-1]}" for m in rep.errors] + \
               [f"warning: {m.split(': ', 1)[-1]}" for m in rep.warnings]

    def _images(self, row: translation.Row) -> str:
        return reader.images_html(self.renderer, row, self.ja) if self.renderer and (row.text or row.speaker) else ""

    def preview(self, rid: str, text: str) -> dict:
        rows = self._rows()
        row = replace(self._row(rows, rid), text=text)
        rows = [row if r.id == rid else r for r in rows]
        return {"images": self._images(row), "problems": self.problems(rows, rid)}

    def guard(self, row: translation.Row) -> str:
        """Why saving `row` needs a confirmation ("" if it does not)."""
        locked = translation.load_locked(self.lang)
        if row.id in locked:
            return f"{row.id} is locked ({locked[row.id][1] or 'owner ruling'}): lint fails until it is locked again."
        if any(k == "JOKE" for k, _ in row.comments):
            return f"{row.id} carries a joke (# JOKE): make sure the English still has it (D-010)."
        for term, items, ruling in translation.load_joke_names(self.lang):
            if any(row.id in translation.expand_ids(i, [row.id]) for i in items):
                return f"{row.id} must keep the joke name {term!r} ({ruling or 'D-010'})."
        return ""

    def save(self, rid: str, text: str, confirmed: bool = False) -> dict:
        row = self._row(self._rows(), rid)
        why = self.guard(row)
        if why and not confirmed:
            return {"confirm": why}
        rep = edits.apply([edits.Edit(rid, row.text, text)], translation.lang_dir(self.lang))
        if rep.conflicts:
            return {"error": "; ".join(rep.conflicts)}
        row = self._row(self._rows(), rid)
        fmt = self.layout.fmt
        return {"status": translation.load_status(self.lang).get(rid, "?"), "changed": len(self.changes()),
                "html": html.escape(translation.compose(row.speaker, row.text, fmt)), "images": self._images(row)}

    def changes(self) -> list[edits.Edit]:
        return [edits.Edit(r.id, self.start[r.id], r.text) for r in self._rows()
                if r.id in self.start and r.text != self.start[r.id]]


def serve(lang: str, port: int = PORT, with_images: bool = True, log=print) -> int:
    ed = Editor(lang, with_images)
    page = reader.page_html(lang, with_images, edit=SCRIPT).encode("utf-8")
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _ok_host(self) -> bool:
            if self.headers.get("Host") in hosts:
                return True
            self._send(403, b"forbidden", "text/plain")
            return False

        def do_GET(self) -> None:
            if not self._ok_host():
                return
            if self.path == "/":
                self._send(200, page, "text/html; charset=utf-8")
            elif self.path == "/export":
                tmp = config.WORK / "reader" / f"edits-{lang}.tsv"
                tmp.parent.mkdir(parents=True, exist_ok=True)
                edits.write(tmp, ed.changes())
                self._send(200, tmp.read_bytes(), "text/tab-separated-values; charset=utf-8",
                           {"Content-Disposition": f'attachment; filename="edits-{lang}.tsv"'})
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self) -> None:
            if not self._ok_host():
                return
            if self.headers.get("Content-Type") != "application/json":
                self._send(415, b"json only", "text/plain")
                return
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                if self.path == "/preview":
                    out = ed.preview(body["id"], body["text"])
                elif self.path == "/save":
                    out = ed.save(body["id"], body["text"], bool(body.get("confirmed")))
                else:
                    self._send(404, b"not found", "text/plain")
                    return
            except (KeyError, ValueError) as e:
                out = {"error": str(e), "problems": [str(e)], "images": ""}
            self._send(200, json.dumps(out).encode("utf-8"), "application/json")

        def log_message(self, *args) -> None:
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    log(f"reader --edit: http://127.0.0.1:{port}/ (Ctrl+C to stop; saves go to translation/{lang}/)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        n = len(ed.changes())
        if n:
            log(f"reader --edit: {n} rows changed this session (`git diff translation/{lang}`)")
    return 0
