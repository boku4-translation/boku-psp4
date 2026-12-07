"""`boku4 gui`: the patcher's window (stdlib tkinter only). Same job as `boku4 patch`: it runs
patcher.run in a worker thread and shows its log."""

from __future__ import annotations

import json
import queue
import shutil
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from boku4 import patcher

PSPDECRYPT_HINT = "pspdecrypt is not included with this patcher. The README says where to get it."


def payload_langs(payload: Path) -> list[str]:
    try:
        return list(json.loads((payload / "manifest.json").read_text(encoding="utf-8"))["langs"])
    except (OSError, ValueError, KeyError):
        return ["en"]


class App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("Boku no Natsuyasumi 4 - English patcher")
        root.minsize(720, 520)
        self.q: queue.Queue = queue.Queue()
        self.running = False
        self.t0 = 0.0
        self.out_touched = False

        self.iso = tk.StringVar()
        self.out = tk.StringVar()
        self.fmt = tk.StringVar(value="iso")
        self.lang = tk.StringVar(value="en")
        self.custom = tk.StringVar()
        found = patcher.try_find_pspdecrypt(None)
        self.tool = tk.StringVar(value=str(found) if found else "")
        self.status = tk.StringVar(value="Ready.")
        self.widgets: list[tk.Widget] = []

        f = ttk.Frame(root, padding=10)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        r = 0
        self._row(f, r, "Your ISO", self.iso, [("Browse...", self._pick_iso)])
        r += 1
        self.out_entry = self._row(f, r, "Output file", self.out, [("Browse...", self._pick_out)])
        self.out_entry.bind("<Key>", lambda e: setattr(self, "out_touched", True))
        r += 1
        ttk.Label(f, text="Format").grid(row=r, column=0, sticky="w", pady=3)
        fr = ttk.Frame(f)
        fr.grid(row=r, column=1, sticky="w")
        formats = [("iso", "ISO"), ("cso", "CSO (smaller)")]
        if shutil.which("chdman"):
            formats.append(("chd", "CHD"))
        for val, text in formats:
            b = ttk.Radiobutton(fr, text=text, value=val, variable=self.fmt, command=self._fmt_changed)
            b.pack(side="left", padx=(0, 12))
            self.widgets.append(b)
        r += 1
        ttk.Label(f, text="Language").grid(row=r, column=0, sticky="w", pady=3)
        self.lang_box = ttk.Combobox(f, textvariable=self.lang, values=payload_langs(patcher.default_payload()),
                                     state="readonly", width=10)
        self.lang_box.grid(row=r, column=1, sticky="w")
        self.lang_box.bind("<<ComboboxSelected>>", lambda e: self._fmt_changed())
        self.widgets.append(self.lang_box)
        if self.lang.get() not in self.lang_box["values"] and self.lang_box["values"]:
            self.lang.set(self.lang_box["values"][0])
        r += 1
        self._row(f, r, "Custom translation\n(optional)", self.custom,
                  [("Folder...", self._pick_folder), ("Edits file...", self._pick_edits)])
        r += 1
        self._row(f, r, "pspdecrypt", self.tool, [("Browse...", self._pick_tool)])
        r += 1
        if not found:
            ttk.Label(f, text=PSPDECRYPT_HINT, foreground="#a03000").grid(row=r, column=1, sticky="w")
            r += 1
        self.go = ttk.Button(f, text="Patch", command=self._start)
        self.go.grid(row=r, column=1, sticky="w", pady=8)
        self.widgets.append(self.go)
        r += 1
        self.log = scrolledtext.ScrolledText(f, height=14, state="disabled", wrap="word")
        self.log.grid(row=r, column=0, columnspan=3, sticky="nsew")
        f.rowconfigure(r, weight=1)
        r += 1
        ttk.Label(f, textvariable=self.status).grid(row=r, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.iso.trace_add("write", lambda *a: self._auto_out())
        root.after(100, self._pump)

    def _row(self, f, r, label, var, buttons):
        ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=3)
        e = ttk.Entry(f, textvariable=var)
        e.grid(row=r, column=1, sticky="ew", padx=(0, 6))
        self.widgets.append(e)
        bf = ttk.Frame(f)
        bf.grid(row=r, column=2, sticky="e")
        for text, cmd in buttons:
            b = ttk.Button(bf, text=text, command=cmd)
            b.pack(side="left", padx=2)
            self.widgets.append(b)
        return e

    # --- pickers
    def _pick_iso(self) -> None:
        p = filedialog.askopenfilename(title="Your Boku no Natsuyasumi 4 ISO",
                                       filetypes=[("PSP ISO", "*.iso"), ("All files", "*.*")])
        if p:
            self.iso.set(p)

    def _pick_out(self) -> None:
        ext = "." + self.fmt.get()
        p = filedialog.asksaveasfilename(title="Output file", defaultextension=ext, initialfile=Path(self.out.get()).name,
                                         filetypes=[(self.fmt.get().upper(), "*" + ext), ("All files", "*.*")])
        if p:
            self.out.set(p)
            self.out_touched = True

    def _pick_folder(self) -> None:
        p = filedialog.askdirectory(title="Folder of translation .tsv files")
        if p:
            self.custom.set(p)

    def _pick_edits(self) -> None:
        p = filedialog.askopenfilename(title="Edits file", filetypes=[("TSV", "*.tsv"), ("All files", "*.*")])
        if p:
            self.custom.set(p)

    def _pick_tool(self) -> None:
        p = filedialog.askopenfilename(title="pspdecrypt", filetypes=[("Program", "*.exe"), ("All files", "*.*")])
        if p:
            self.tool.set(p)

    def _auto_out(self) -> None:
        if self.iso.get().strip() and not self.out_touched:
            self.out.set(str(patcher.default_output(Path(self.iso.get().strip()), self.lang.get(), self.fmt.get())))

    def _fmt_changed(self) -> None:
        cur = self.out.get().strip()
        if cur and self.out_touched:
            self.out.set(str(Path(cur).with_suffix("." + self.fmt.get())))
        else:
            self._auto_out()

    # --- running
    def _emit(self, line: str) -> None:
        self.q.put(("log", str(line)))

    def _set_enabled(self, on: bool) -> None:
        for w in self.widgets:
            try:
                w.configure(state=("normal" if on else "disabled") if w is not self.lang_box
                            else ("readonly" if on else "disabled"))
            except tk.TclError:
                pass

    def _start(self) -> None:
        iso = self.iso.get().strip()
        out = self.out.get().strip()
        if not iso or not Path(iso).is_file():
            messagebox.showerror("Patcher", "Choose your Boku no Natsuyasumi 4 ISO first.")
            return
        if not out:
            messagebox.showerror("Patcher", "Choose an output file.")
            return
        custom = self.custom.get().strip()
        tool = self.tool.get().strip()
        if custom and not Path(custom).exists():
            messagebox.showerror("Patcher", f"Custom translation not found: {custom}")
            return
        args = dict(iso=Path(iso), out=Path(out), lang=self.lang.get() or "en",
                    translation=Path(custom) if custom else None, fmt=self.fmt.get(),
                    pspdecrypt=Path(tool) if tool else None)
        self.running = True
        self.t0 = time.monotonic()
        self._set_enabled(False)
        self.status.set("Working... 0:00 (about 10-15 minutes)")
        self._append(f"--- patching {Path(iso).name} ---")
        threading.Thread(target=self._work, args=(args,), daemon=True).start()

    def _work(self, a: dict) -> None:
        try:
            rc = patcher.run(a["iso"], a["out"], a["lang"], a["translation"], a["fmt"], None, a["pspdecrypt"],
                             False, self._emit)
            self.q.put(("done", rc, str(a["out"])))
        except SystemExit as e:
            self.q.put(("fail", str(e.code) if e.code not in (None, 0) else "stopped"))
        except Exception as e:  # noqa: BLE001 - show anything to the player
            self.q.put(("fail", f"{type(e).__name__}: {e}"))

    def _append(self, line: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _pump(self) -> None:
        try:
            while True:
                m = self.q.get_nowait()
                if m[0] == "log":
                    self._append(m[1])
                elif m[0] == "done":
                    self._finish(m[1] == 0, m[2] if m[1] == 0 else "The build stage failed (see the log).")
                else:
                    self._append(m[1])
                    self._finish(False, m[1])
        except queue.Empty:
            pass
        if self.running:
            s = int(time.monotonic() - self.t0)
            self.status.set(f"Working... {s // 60}:{s % 60:02d}")
        self.root.after(200, self._pump)

    def _finish(self, ok: bool, info: str) -> None:
        self.running = False
        self._set_enabled(True)
        s = int(time.monotonic() - self.t0)
        t = f"{s // 60}:{s % 60:02d}"
        if ok:
            self.status.set(f"Done in {t}.")
            self._append(f"--- done: {info} ---")
            messagebox.showinfo("Patcher", f"Done in {t}.\n\nPatched game: {info}")
        else:
            self.status.set(f"Failed after {t}.")
            self._append("--- failed ---")
            messagebox.showerror("Patcher", info)


def main() -> int:
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0
