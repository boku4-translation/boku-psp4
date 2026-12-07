"""Single cross-platform entry point: `uv run boku4 <verb>`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Verb -> sprint that implements it. Every recurring command becomes a verb here.
STUBS: dict[str, tuple[str, str]] = {}


def _stub(sprint: str):
    def run(args: argparse.Namespace) -> int:
        print(f"boku4 {args.verb}: not implemented ({sprint})", file=sys.stderr)
        return 2

    return run


def _doctor(args: argparse.Namespace) -> int:
    from boku4 import doctor

    return doctor.run(verbose=args.verbose)


def _audit(args: argparse.Namespace) -> int:
    from boku4 import audit

    if args.target == "payload":
        from boku4 import payload

        return payload.run_check(Path(args.dir) if args.dir else payload.OUT)
    if not args.staged:
        print("boku4 audit: pass --staged (or the 'payload' target, S15)", file=sys.stderr)
        return 2
    return audit.run_staged()


def _patch(args: argparse.Namespace) -> int:
    from boku4 import patcher

    iso = Path(args.iso)
    out = Path(args.out) if args.out else patcher.default_output(iso, args.lang, args.format)
    return patcher.run(iso, out, args.lang, Path(args.translation) if args.translation else None, args.format,
                       Path(args.payload) if args.payload else None,
                       Path(args.pspdecrypt) if args.pspdecrypt else None, args.keep)


def _gui(args: argparse.Namespace) -> int:
    from boku4 import gui

    return gui.main()


def _release(args: argparse.Namespace) -> int:
    from boku4 import release

    return release.run(skip_build=args.skip_build)


def _patch_stage(args: argparse.Namespace) -> int:
    from boku4 import patcher

    return patcher.stage(Path(args.iso), Path(args.out), args.lang, Path(args.record))


def _apply_edits(args: argparse.Namespace) -> int:
    from boku4 import edits, translation

    rep = edits.apply(edits.read(Path(args.file)), translation.lang_dir(args.lang))
    print(f"apply-edits: {rep.applied} applied, {rep.already} already in, {len(rep.conflicts)} conflicts")
    for c in rep.conflicts:
        print(f"  conflict: {c}")
    return 1 if rep.conflicts else 0


def _payload(args: argparse.Namespace) -> int:
    from boku4 import payload

    out = Path(args.out) if args.out else payload.OUT
    payload.write(out, args.langs.split(","))
    return payload.run_check(out)


def _voice(args: argparse.Namespace) -> int:
    from boku4 import voice

    if args.subtitles:
        from boku4 import subtitles

        subtitles.write_source()
        return 0
    return voice.run(only=args.only, jobs=args.jobs)


def _whisper(args: argparse.Namespace) -> int:
    from boku4 import voice

    return voice.whisper(args.kind.split(","), args.limit, timed=args.timed)


def _movie_sheets(args: argparse.Namespace) -> int:
    from boku4 import config, moviesheet

    iso = Path(args.iso) if args.iso else config.BUILD / f"boku4-{args.lang}.iso"
    return moviesheet.run(iso, args.movies.split(",") if args.movies else list(moviesheet.MOVIES), args.lang,
                          watch=args.watch)


def _import(args: argparse.Namespace) -> int:
    from boku4 import config, importer

    return importer.run(Path(args.iso) if args.iso else config.iso(), config.DISC)


def _build(args: argparse.Namespace) -> int:
    from boku4 import build, config, importer

    if args.lang:
        # a language build: our EBOOT patches, our fonts and the translation, over a null repack
        args.mode = args.mode or "null"
        args.eboot = args.font = True
    if args.mode is None:
        print("boku4 build: choose --null, --recompress or --lang", file=sys.stderr)
        return 2
    src = config.iso()
    name = f"boku4-{args.lang}.iso" if args.lang else f"boku4-{args.mode}{'-eboot' if args.eboot else ''}.iso"
    out = Path(args.out) if args.out else config.BUILD / name
    texts = None
    if args.text:
        from boku4 import extract

        texts = extract.read_tsv(Path(args.text))
    if args.lang:
        return 0 if build.build_lang(src, out, args.lang, fill=args.fill, extra_texts=texts, level=args.level) else 1
    digest = build.build(src, out, args.mode, level=args.level, with_eboot=args.eboot, texts=texts,
                         with_font=args.font)
    if args.mode == "null" and not args.eboot and not args.text and not args.font:
        same = digest == importer.ISO_SHA256
        print(f"null build: {'byte-identical to the original' if same else 'DIFFERS from the original'}")
        return 0 if same else 1
    return 0


def _tl_init(args: argparse.Namespace) -> int:
    from boku4 import translation

    translation.init(args.lang, translation.Japanese.load())
    return 0


def _lint(args: argparse.Namespace) -> int:
    from boku4 import lint

    return lint.run(args.lang, args.verbose, args.stats)


def _lock(args: argparse.Namespace) -> int:
    from boku4 import translation

    ids = list(args.ids)
    if args.from_tsv:
        lines = Path(args.from_tsv).read_text(encoding="utf-8").splitlines()[1:]
        ids += [ln.split("\t", 1)[0] for ln in lines if ln.strip() and not ln.startswith("#")]
    try:
        added, had = translation.lock(args.lang, ids, args.ruling)
    except ValueError as e:
        print(f"boku4 lock: {e}", file=sys.stderr)
        return 2
    print(f"lock: {added} rows added to locked.tsv ({args.ruling}), {had} already locked")
    return 0


def _status(args: argparse.Namespace) -> int:
    from boku4 import translation

    if not args.set:
        total, per = translation.status_counts(args.lang)
        show = lambda c: ", ".join(f"{s} {c[s]}" for s in translation.STATUSES if c[s])
        print(f"all: {show(total)}")
        for f, c in per.items():
            print(f"  {f}: {show(c)}")
        return 0
    try:
        r = translation.set_status(args.lang, args.targets, args.set, args.force)
    except ValueError as e:
        print(f"boku4 status: {e}", file=sys.stderr)
        return 2
    print(f"status {args.set}: set {r['set']}, skipped {r['skipped']} at reviewed+, refused {r['refused']} empty")
    return 0


def _extract(args: argparse.Namespace) -> int:
    from boku4 import extract

    out = Path(args.out) if args.out else extract.default_tsv()
    return extract.run_extract(out, args.check, not args.no_stress)


def _emu(args: argparse.Namespace) -> int:
    from boku4 import config, emu

    iso = Path(args.iso) if args.iso else config.BUILD / "boku4-null.iso"
    return emu.shot(iso, Path(args.out), args.wait, Path(args.compare) if args.compare else None,
                    args.threshold)


def _render_font(args: argparse.Namespace) -> int:
    from boku4 import font

    out = Path(args.out)
    paths = font.render_sheets(out, args.per_sheet)
    print(f"render-font: wrote {len(paths)} sheets to {out}")
    if args.ocr:
        from boku4 import glyphocr

        table = font.load_table() if font.TABLE.is_file() else {}
        rows, disagree = [], 0
        for i, cands in glyphocr.propose(font.atlas()):
            label = table.get(i, ("", ""))[0]
            disagree += bool(label) and label != cands[0][0]
            rows.append(f"{i:03X}\t{label}\t" + " ".join(f"{c}:{v:.2f}" for c, v in cands))
        (out / "ocr.tsv").write_text("index\tlabel\tocr_top3\n" + "\n".join(rows) + "\n",
                                     encoding="utf-8", newline="\n")
        print(f"render-font: wrote {out / 'ocr.tsv'} (OCR top-1 differs from glyphs.tsv on {disagree})")
    return 0


def _font(args: argparse.Namespace) -> int:
    from boku4 import latinfont

    return latinfont.run(args.inject, args.charmap)


def _script_pack(args: argparse.Namespace) -> int:
    from boku4 import scriptpack

    return scriptpack.run(Path(args.out) if args.out else None,
                          Path(args.scenes) if args.scenes else None, args.stats)


def _smoke(args: argparse.Namespace) -> int:
    from boku4 import config, smoke

    iso = Path(args.iso) if args.iso else config.iso()
    return smoke.run(iso, Path(args.out), args.timeout, args.verbose,
                     Path(args.save_state) if args.save_state else None, args.advance, args.fresh)


def _vwf_check(args: argparse.Namespace) -> int:
    from boku4 import vwfcheck

    return vwfcheck.run(rebuild=not args.no_build, settle=args.settle, reuse=args.reuse)


def _dis(args: argparse.Namespace) -> int:
    from boku4 import dis

    return dis.run(int(args.addr, 16), args.count, args.xref)


def _textures(args: argparse.Namespace) -> int:
    from boku4 import textures

    if args.dump:
        return textures.dump(args.dump)
    return textures.run(args.lang, args.gallery, only=args.only)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="boku4", description=__doc__)
    sub = p.add_subparsers(dest="verb", required=True, metavar="<verb>")

    d = sub.add_parser("doctor", help="check tools, local.toml, the ISO and disc/")
    d.add_argument("-v", "--verbose", action="store_true")
    d.set_defaults(func=_doctor)

    i = sub.add_parser("import", help="verify the ISO and unpack it into disc/")
    i.add_argument("--iso", help="ISO path (default: disc.iso in local.toml)")
    i.set_defaults(func=_import)

    b = sub.add_parser("build", help="build an ISO into build/")
    mode = b.add_mutually_exclusive_group()
    mode.add_argument("--null", dest="mode", action="store_const", const="null",
                      help="repack without changes; must be byte-identical")
    mode.add_argument("--recompress", dest="mode", action="store_const", const="recompress",
                      help="recompress every gzip/gzx member (writer stress test)")
    b.add_argument("--font", action="store_true", help="use build/font/ (our Latin cells; run `boku4 font --inject` first)")
    b.add_argument("--level", type=int, default=9, help="zlib level for --recompress (1 = grow members)")
    b.add_argument("--eboot", action="store_true",
                   help="also patch the EBOOT (decrypt, armips asm/main.asm, apply the patch record)")
    b.add_argument("--text", help="TSV (id, text columns) whose map texts replace the originals")
    b.add_argument("--lang", help="language build from translation/<lang>/ (implies --null --eboot --font)")
    b.add_argument("--fill", choices=["none", "id"], default="none",
                   help="with --lang: untranslated lines stay Japanese (none) or show their id (id)")
    b.add_argument("--out", help="output ISO (default: build/boku4-<mode>[-eboot].iso, build/boku4-<lang>.iso)")
    b.set_defaults(func=_build)

    ti = sub.add_parser("tl-init", help="add stub rows (ids only) to translation/<lang>/ for every Japanese line not covered")
    ti.add_argument("--lang", default="en")
    ti.set_defaults(func=_tl_init)

    li = sub.add_parser("lint", help="check translation/<lang>/ against the local Japanese (ids, fit, effects, locks, surfaces)")
    li.add_argument("--lang", default="en")
    li.add_argument("-v", "--verbose", action="store_true", help="also list overrides")
    li.add_argument("--stats", action="store_true", help="also print status, dash and comment counts")
    li.set_defaults(func=_lint)

    lk = sub.add_parser("lock", help="lock rows' current wording in locked.tsv under an owner ruling")
    lk.add_argument("--lang", default="en")
    lk.add_argument("--ruling", required=True, help="the DECISIONS entry, e.g. D-009.8")
    lk.add_argument("--from", dest="from_tsv", help="a TSV whose first column lists the ids (header skipped)")
    lk.add_argument("ids", nargs="*")
    lk.set_defaults(func=_lock)

    ss = sub.add_parser("status", help="status counts per file, or --set a status on TSV files / row ids")
    ss.add_argument("--lang", default="en")
    ss.add_argument("--set", choices=["undrafted", "drafted", "reviewed", "checked", "rendered", "finalized"])
    ss.add_argument("--force", action="store_true", help="also change rows at reviewed or later")
    ss.add_argument("targets", nargs="*", help="TSV paths or row ids (with --set)")
    ss.set_defaults(func=_status)

    rn = sub.add_parser("render", help="draw every translated row's pages with the vwf mirror -> work/render/<lang>/")
    rn.add_argument("--lang", default="en")
    rn.add_argument("--promote", action="store_true", help="move rows at `checked` to `rendered`")
    rn.set_defaults(func=lambda a: __import__("boku4.reader").reader.run_render(a.lang, a.promote))

    st = sub.add_parser("states", help="warp savestates, one per day, in work/states/<iso-stem>/ (or --check them)")
    st.add_argument("iso", nargs="?", help="ISO the states are made from and only work on (default: build/boku4-null.iso)")
    st.add_argument("--base", action="store_true", help="remake the free-control base state first (done anyway when the ISO changed since the set was made)")
    st.add_argument("--check", action="store_true", help="gate: the set matches the ISO (manifest.json), every day state loads with its day and a live picture")
    st.add_argument("--days", help="comma-separated days (default: 1-31)")
    st.set_defaults(func=lambda a: __import__("boku4.states").states.run(
        Path(a.iso) if a.iso else None, a.base, a.check,
        [int(x) for x in a.days.split(",")] if a.days else None))

    pl = sub.add_parser("play", help="open PPSSPP on a day's warp state for a person to play; F10 screenshots -> work/play/")
    pl.add_argument("day", type=int)
    pl.add_argument("--iso", help="ISO (default: build/boku4-en.iso); its state set must match it")
    pl.set_defaults(func=lambda a: __import__("boku4.states").states.play(Path(a.iso) if a.iso else None, a.day))

    wt = sub.add_parser("warp", help="walk into any map from the base state and save it as a state (work/states/<iso>/MAP.ppst)")
    wt.add_argument("map", help="map name, e.g. B01000")
    wt.add_argument("--iso")
    wt.add_argument("--day", type=int, default=1)
    wt.add_argument("--var", action="append", metavar="N=V", help="poke a script variable first (hex, e.g. E8=1 = fishing rod)")
    wt.set_defaults(func=lambda a: __import__("boku4.states").states.warp_to(Path(a.iso) if a.iso else None, a.map, a.day, a.var))

    sw = sub.add_parser("sweep", help="load each day state, reach the first dialogue, write dayNN.png and a labelled sheet.png")
    sw.add_argument("--iso", help="ISO (default: build/boku4-en.iso); its state set (`boku4 states <iso>`) must match it")
    sw.add_argument("--days", help="days, e.g. 1-31 or 3,5,9-12 (default: 1-31)")
    sw.add_argument("--out", help="output folder (default: work/sweep/)")
    sw.set_defaults(func=lambda a: __import__("boku4.sweep").sweep.run(
        Path(a.iso) if a.iso else None, a.days, Path(a.out) if a.out else None))

    mn = sub.add_parser("menus", help="menu screenshot sweep in PPSSPP: state, pokes, button steps -> work/menus/")
    mn.add_argument("sweep", nargs="?", help="named sweep (boku4.menus.SWEEPS) or a name for the captures")
    mn.add_argument("steps", nargs="*", help="button:wait[:capture-name] ('w' = just wait)")
    mn.add_argument("--state", help="savestate made on the tested ISO (default: work/states/en-base.ppst)")
    mn.add_argument("--iso", help="ISO (default: build/boku4-en.iso)")
    mn.add_argument("--poke", action="append", default=[], help="addr=hex, gs+off=hex or *addr*off+off=hex (pointer chain), written after the load")
    mn.set_defaults(func=lambda a: __import__("boku4.menus").menus.run(
        a.sweep, a.steps, Path(a.state) if a.state else None, Path(a.iso) if a.iso else None, a.poke))

    rd = sub.add_parser("reader",help="write work/reader/<lang>.html: Japanese and English side by side (local only)")
    rd.add_argument("--lang", default="en")
    rd.add_argument("--no-images", action="store_true", help="skip the rendered pages")
    rd.add_argument("--edit", action="store_true",
                    help="serve it on 127.0.0.1 with editable English, live preview and lint (saves to translation/)")
    rd.add_argument("--port", type=int, default=8765)
    rd.set_defaults(func=lambda a: (__import__("boku4.readedit").readedit.serve(a.lang, a.port, not a.no_images)
                                    if a.edit else __import__("boku4.reader").reader.run_reader(a.lang, not a.no_images)))

    jr = sub.add_parser("joke-review", help="write work/joke-review.html: owner page to rule on joke findings (local only)")
    jr.add_argument("--lang", default="en")
    jr.add_argument("--reviews", help="glob of review TSVs (default: translation/<lang>/review/j1-r*.tsv)")
    jr.add_argument("--extra", help="markdown file shown raw at the top as 'Other questions'")
    jr.set_defaults(func=lambda a: __import__("boku4.jokereview").jokereview.run(a.lang, a.reviews, a.extra))

    x = sub.add_parser("extract", help="write the map text table work/text/ja.tsv (game text: never commit)")
    x.add_argument("--out", help="TSV to write (default: work/text/ja.tsv)")
    x.add_argument("--check", action="store_true",
                   help="gate: reinsert every text from the TSV and require byte-identical slots")
    x.add_argument("--no-stress", action="store_true", help="with --check: skip the grow/shrink stress")
    x.set_defaults(func=_extract)

    e = sub.add_parser("emu", help="boot an ISO in PPSSPP, wait, capture the window, quit")
    e.add_argument("iso", nargs="?", help="ISO to boot (default: build/boku4-null.iso)")
    e.add_argument("--wait", type=float, default=30.0, help="seconds after launch before the capture")
    e.add_argument("--out", default="work/emu-shot.png", help="PNG to write")
    e.add_argument("--compare", help="reference PNG thumbnail (.thumb) from an earlier capture")
    e.add_argument("--threshold", type=float, default=12.0, help="max mean luma difference (0-255)")
    e.set_defaults(func=_emu)

    f = sub.add_parser("render-font", help="render labeled font sheets into work/ (game pixels: never commit)")
    f.add_argument("--out", default="work/font", help="output folder")
    f.add_argument("--per-sheet", type=int, default=256)
    f.add_argument("--ocr", action="store_true",
                   help="also write ocr.tsv: template-OCR top-3 per glyph vs glyphs.tsv (Windows)")
    f.set_defaults(func=_render_font)

    ft = sub.add_parser("font", help="build our Latin font: widths.bin, preview PNG, optional patched game fonts")
    ft.add_argument("--inject", action="store_true",
                    help="also write build/font/sysdata.bin and def_font.bin with our glyphs (game bytes: build/ only)")
    ft.add_argument("--charmap", action="store_true",
                    help="regenerate font/charmap.tsv from cell usage in work/text/ja.tsv")
    ft.set_defaults(func=_font)

    sm = sub.add_parser("smoke", help="boot an ISO, play to the first dialogue, detect it in RAM, capture it")
    sm.add_argument("iso", nargs="?", help="ISO to boot (default: the original from local.toml)")
    sm.add_argument("--out", default="work/smoke.png", help="PNG to write")
    sm.add_argument("--timeout", type=float, default=150.0, help="seconds before giving up")
    sm.add_argument("--advance", type=int, default=0,
                    help="then press on through N more strings, capturing each (<out>-N.png/.txt)")
    sm.add_argument("--save-state", help="also save a PPSSPP savestate at the dialogue to this path")
    sm.add_argument("--fresh", action="store_true",
                    help="play the new-game path even when this build's first-dialogue state is cached")
    sm.add_argument("-v", "--verbose", action="store_true", help="log the message object every 3 s")
    sm.set_defaults(func=_smoke)

    vc = sub.add_parser("vwf-check", help="calibration gate: font/calibration.txt in PPSSPP vs the vwf mirror, pixel for pixel")
    vc.add_argument("--no-build", action="store_true", help="reuse build/vwf-check.iso")
    vc.add_argument("--settle", type=float, default=0.25, help="seconds from a new string pointer to its first drawn frame")
    vc.add_argument("--reuse", action="store_true", help="compare the shots of the last run again (no PPSSPP)")
    vc.set_defaults(func=_vwf_check)

    ds = sub.add_parser("dis", help="disassemble the static EBOOT at a vaddr, or list its xrefs (RE; prints only)")
    ds.add_argument("addr", help="virtual address (hex)")
    ds.add_argument("-n", "--count", type=int, default=40, help="instructions to print")
    ds.add_argument("--xref", action="store_true", help="list jal / word references to addr instead")
    ds.set_defaults(func=_dis)

    sp = sub.add_parser("script-pack", help="whole map script in game order -> work/script-ja.txt (never commit)")
    sp.add_argument("--out", help="script file (default: work/script-ja.txt)")
    sp.add_argument("--scenes", help="scene table (default: work/text/scenes.tsv)")
    sp.add_argument("--stats", action="store_true", help="print lines/unique/voiced per day")
    sp.set_defaults(func=_script_pack)

    a = sub.add_parser("audit", help="legal/size audit (pre-commit hook)")
    a.add_argument("target", nargs="?", choices=["payload"], help="payload audit (S15)")
    a.add_argument("--staged", action="store_true", help="audit the git index")
    a.add_argument("--dir", help="payload folder for the payload audit (default build/payload)")
    a.set_defaults(func=_audit)

    pt = sub.add_parser("patch", help="the player's patcher: original ISO in, English ISO/CSO/CHD out")
    pt.add_argument("iso", help="your Boku no Natsuyasumi 4 ISO (UCJS-10095 v1.02)")
    pt.add_argument("--out", help="output file (default: next to the ISO, <name>-<lang>.<format>)")
    pt.add_argument("--format", default="iso", choices=["iso", "cso", "chd"], help="chd needs chdman on the PATH")
    pt.add_argument("--lang", default="en")
    pt.add_argument("--translation", help="a folder of translation TSVs, or an edits file, to use instead")
    pt.add_argument("--payload", help="payload folder (default: next to the patcher, or build/payload)")
    pt.add_argument("--pspdecrypt", help="path to pspdecrypt")
    pt.add_argument("--keep", action="store_true", help="keep the temporary workspace (debugging)")
    pt.set_defaults(func=_patch)

    g = sub.add_parser("gui", help="the patcher's window (tkinter)")
    g.set_defaults(func=_gui)

    rl = sub.add_parser("release", help="build the frozen patcher (PyInstaller) and package release/boku4-patch-<v>-windows.zip")
    rl.add_argument("--skip-build", action="store_true", help="reuse build/dist and build/payload as they are")
    rl.set_defaults(func=_release)

    ps = sub.add_parser("_patch-stage")      # internal: the patcher's build stage, in its workspace
    ps.add_argument("iso")
    ps.add_argument("out")
    ps.add_argument("lang")
    ps.add_argument("record")
    ps.set_defaults(func=_patch_stage)

    ae = sub.add_parser("apply-edits", help="merge an edits file (id, old, new) into translation/<lang>/")
    ae.add_argument("file")
    ae.add_argument("--lang", default="en")
    ae.set_defaults(func=_apply_edits)

    pa = sub.add_parser("payload", help="write the patcher's payload (our files + the EBOOT code record) "
                        "-> build/payload/ (docs/payload-format.md)")
    pa.add_argument("--langs", default="en", help="comma list of translation/<lang> folders to ship")
    pa.add_argument("--out", help="folder (default build/payload)")
    pa.set_defaults(func=_payload)

    tx = sub.add_parser("textures", help="check the texture overlays of textures/<lang>/ against the disc import")
    tx.add_argument("--lang", default="en")
    tx.add_argument("--gallery", action="store_true", help="also write work/textures/<lang>/gallery.html (before/after)")
    tx.add_argument("--dump", metavar="PREFIX", help="instead: decode every texture under a cdimg path prefix to "
                    "work/textures/dump/, with its sprite list")
    tx.add_argument("--only", metavar="TEXT", help="only the textures whose spec file name or cdimg path contains TEXT")
    tx.set_defaults(func=_textures)

    vo = sub.add_parser("voice", help="decode every sound bank (vgmstream) -> work/voice/wav/ and work/voice/clips.tsv "
                        "(game audio: never commit)")
    vo.add_argument("--only", metavar="TEXT", help="only the banks whose path under cdimg/sound contains TEXT "
                    "(writes clips-partial.tsv)")
    vo.add_argument("--jobs", type=int, default=8, help="banks decoded in parallel (default 8)")
    vo.add_argument("--subtitles", action="store_true", help="instead: write the subtitle rows' Japanese (what "
                    "Whisper heard) to work/voice/ja.tsv for tl-init, lint and the reader")
    vo.set_defaults(func=_voice)

    wh = sub.add_parser("whisper", help="transcribe decoded sounds with tools/whisper -> work/voice/whisper.jsonl "
                        "(game speech: never commit)")
    wh.add_argument("--kind", default="voice-only,bank-only",
                    help="comma list of clips.tsv kinds (text, voice-only, bank-only, bgm, aq, se)")
    wh.add_argument("--limit", type=int, help="only the first N sounds")
    wh.add_argument("--timed", action="store_true", help="word timestamps, into work/voice/movies-timed.jsonl "
                    "(the movie cue timing; use with --kind movie)")
    wh.set_defaults(func=_whisper)

    ms = sub.add_parser("movie-sheets", help="play each movie in PPSSPP, one shot a second -> "
                        "work/movies/<lang>/<movie>/sheet.png (the subtitle check; game pixels: never commit)")
    ms.add_argument("--lang", default="en")
    ms.add_argument("--iso", help="ISO to play (default build/boku4-<lang>.iso)")
    ms.add_argument("--movies", help="comma list (default all 7: mv01,mv03,mv02_1..mv02_5)")
    ms.add_argument("--watch", action="store_true", help="only play the movies (no screenshots: smooth sound)")
    ms.set_defaults(func=_movie_sheets)

    for verb, (sprint, helptext) in STUBS.items():
        s = sub.add_parser(verb, help=f"{helptext} [{sprint}]")
        s.add_argument("rest", nargs=argparse.REMAINDER)
        s.set_defaults(func=_stub(sprint))
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except Exception as e:  # config problems etc.: one line, not a traceback
        from boku4.config import ConfigError

        if isinstance(e, ConfigError):
            print(f"boku4 {args.verb}: {e}", file=sys.stderr)
            return 1
        raise


if __name__ == "__main__":
    raise SystemExit(main())
