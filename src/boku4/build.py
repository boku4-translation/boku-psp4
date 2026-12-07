"""`boku4 build`: produce a playable ISO from the user's original.

Modes:
  --null        repack every container level we own (ISO, cdimg0.img, cdimg.idx)
                without changing any member. Gate: output == input, byte for byte.
  --recompress  additionally decompress and recompress every gzip/gzx member and
                rewrite every OFS3 archive that contains one, at every nesting level.
                Exercises all writers; the output must still boot (S01 gate).
  --eboot       (with either mode) also replace EBOOT.BIN with our patched,
                decrypted EBOOT (see src/boku4/eboot.py and research/eboot.md).
  --text TSV    (with either mode) replace map texts (boku4.extract, research/event-bytecode.md).
  --font        (with either mode) use the fonts with our Latin cells from `boku4 font --inject`
                (build/font/; research/renderer.md).
Later sprints add --lang (S07).
"""

from __future__ import annotations

import hashlib
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from boku4 import containers as C
from boku4 import config, dfi, iso

IDX_PATH = "PSP_GAME/USRDIR/cdimg.idx"
IMG_PATH = "PSP_GAME/USRDIR/cdimg0.img"
AQ_DIR = "sound/aq/AQ"
FONT_MEMBERS = {"system/sysdata.bin": "sysdata.bin", "font/def_font.bin": "def_font.bin"}


def recompress(b: bytes, level: int = 9) -> bytes:
    """Rebuild a member with every compressed layer recompressed by our writers."""
    k = C.kind(b)
    if k == "gzip":
        m = C.parse_gzip(b)
        m.data = recompress(m.data, level)
        return C.build_gzip(m, level)
    if k == "gzx":
        m = C.parse_gzx(b)
        m.data = recompress(m.data, level)
        return C.build_gzx(m, level)
    if k == "ofs3":
        a = C.Ofs3(b)
        reps = {}
        for i, e in enumerate(a.entries):
            if e.size:
                child = a.child(i)
                new = recompress(child, level)
                if new != child:
                    reps[i] = new
        try:
            return a.rewrite(reps)
        except ValueError:
            return b  # overlapping children (one archive on the disc): leave it alone
    return b


def _recompress_member(args: tuple[str, bytes, int]) -> tuple[str, bytes]:
    path, b, level = args
    return path, recompress(b, level)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while chunk := f.read(1 << 22):
            h.update(chunk)
    return h.hexdigest()


def patched_eboot(image: iso.IsoImage, log=print, tl=None, record: dict | None = None) -> bytes:
    """Our EBOOT: the code record (assembled with armips, or `record` as the patcher has it), then the
    translation data `tl(base image) -> tldata.TlData` (None: none)."""
    from boku4 import dis, eboot

    enc = image.read_file(image.find(eboot.EBOOT_PATH))
    if record is None:
        tools = {"pspdecrypt": config.path("tools", "pspdecrypt"), "armips": config.path("tools", "armips")}
        base, code, record = eboot.build(enc, tools, config.REPO, config.WORK / "eboot",
                                         config.BUILD / "eboot.patch.json", log)
    else:
        base, code = eboot.from_record(enc, config.path("tools", "pspdecrypt"), record, config.WORK / "eboot")
    return eboot.apply_tl(code, record, tl(dis.image_of(base)) if tl else None)


def build_lang(src_iso: Path, out_iso: Path, lang: str, fill: str = "none", extra_texts: dict | None = None,
               level: int = 9, record: dict | None = None, log=print) -> str:
    """A language build (`build --lang`, and the patcher with the payload's `record`): our EBOOT code
    and translation data, our fonts, the translation and the textures over a null repack."""
    from boku4 import extract, latinfont, tldata, translation

    latinfont.run(do_inject=True, regen_charmap=False)
    texts = translation.texts_for_build(lang, translation.Japanese.load(), translation.Layout.load(lang), fill=fill)
    texts = {**texts, **(extra_texts or {})}
    tl = lambda img: tldata.make(lang, texts, extract.codec().encode, img, log)   # noqa: E731
    return build(src_iso, out_iso, "null", level=level, with_eboot=True, texts=texts, with_font=True,
                 textures_lang=lang, log=log, tl=tl, record=record)


def build(src_iso: Path, out_iso: Path, mode: str, level: int = 9, with_eboot: bool = False,
          texts: dict[str, str] | None = None, with_font: bool = False, textures_lang: str | None = None,
          log=print, tl=None, record: dict | None = None) -> str:
    """Build `out_iso` from `src_iso`; returns its SHA-256. `tl` and `record`: see `patched_eboot`."""
    t0 = time.monotonic()
    out_iso.parent.mkdir(parents=True, exist_ok=True)
    img_tmp = out_iso.with_suffix(".cdimg0.tmp")
    with iso.IsoImage.open(src_iso) as image:
        extra: dict[str, bytes] = {}
        if with_eboot:
            extra["PSP_GAME/SYSDIR/EBOOT.BIN"] = patched_eboot(image, log, tl, record)
        index = dfi.DfiIndex(image.read_file(image.find(IDX_PATH)))
        img_base = image.find(IMG_PATH).lba * iso.SECTOR

        def original(f: dfi.DfiFile) -> bytes:
            return dfi.read_member(image.f, f, img_base) if f.size else b""

        replaced: dict[str, bytes] = {}
        if mode == "recompress":
            todo = [(f.path, original(f), level) for f in index.files
                    if f.size and C.kind(original(f)) in ("gzip", "gzx", "ofs3")]
            log(f"recompressing {len(todo)} container members...")
            with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 1)) as pool:
                for path, new in pool.map(_recompress_member, todo, chunksize=4):
                    replaced[path] = new
            changed = sum(replaced[p] != b for p, b, _ in todo)
            log(f"  {changed} members changed ({time.monotonic() - t0:.0f}s)")
        elif mode != "null":
            raise ValueError(f"unknown build mode {mode}")
        if with_font:
            for path, name in FONT_MEMBERS.items():
                src = config.BUILD / "font" / name
                if not src.is_file():
                    raise FileNotFoundError(f"{src} missing: run `boku4 font --inject` first")
                replaced[path] = src.read_bytes()
            log("font: sysdata.bin and def_font.bin with our Latin cells")

        if texts:   # after the font: system events live in the (font-patched) sysdata.bin
            from boku4 import ebtext, extract, systext

            sys_texts = {i: t for i, t in texts.items() if systext.is_sys(i) and not ebtext.is_ebot(i)}   # EBOT: asm/ebtext.asm
            reps_all = extract.map_replacements(texts)
            enc = extract.codec().encode
            files = systext.by_file({i: enc(t) for i, t in sys_texts.items()})
            # The AQ quiz copies its items into map event texts without a bound: measure the AQ files
            # as they will be built and grow those texts to fit (events.quiz_buffers).
            aq = [f for f in index.files if f.path.startswith(AQ_DIR)]
            cap = 1 + max(len(w) for f in aq for w in systext.aq_items(
                systext.patch_file(f.path, original(f), files[f.path], level) if f.path in files else original(f)))
            log(f"aq: {extract.pad_quiz_buffers(reps_all, cap)} quiz buffer texts padded to {cap} words")
            for name, reps in reps_all.items():
                if name == extract.SYS_EVENTS:
                    f = next(f for f in index.files if f.path == extract.SYSDATA)
                    replaced[f.path] = extract.patch_sysdata(replaced.get(f.path) or original(f), reps)
                    continue
                path = extract.member_path(name)
                f = next(f for f in index.files if f.path == path)
                replaced[path] = extract.patch_member(replaced.get(path) or original(f), reps, level)
            log(f"text: {sum(not systext.is_sys(i) for i in texts)} texts in {len(reps_all)} maps")
            if sys_texts:     # after the SYS14 events: the same sysdata.bin gets both
                for rel, reps in files.items():
                    f = next(f for f in index.files if f.path == rel)
                    replaced[rel] = systext.patch_file(rel, replaced.get(rel) or original(f), reps, level)
                log(f"system text: {len(sys_texts)} texts in {len(files)} files")

        if textures_lang:   # last: the same archives hold text children
            from boku4 import textures

            by_path = {f.path: f for f in index.files}
            new = textures.replacements(textures_lang, lambda p: original(by_path[p]),
                                        lambda p: replaced.get(p) or original(by_path[p]), level)
            replaced.update(new)
            log(f"textures: {len(new)} files with overlays")
            pngs = textures.png_replacements(textures_lang, lambda p: image.read_file(image.find(p)))
            extra.update(pngs)
            log(f"textures: {len(pngs)} ISO pictures ({', '.join(sorted(pngs)) or 'none'})")

        with open(img_tmp, "wb") as out:
            dfi.pack(index, out, lambda f: replaced.get(f.path) or original(f))
    iso.rewrite(src_iso, out_iso, {IDX_PATH: index.to_bytes(), IMG_PATH: img_tmp, **extra})
    img_tmp.unlink()
    digest = sha256_file(out_iso)
    log(f"wrote {out_iso} ({out_iso.stat().st_size} bytes, {time.monotonic() - t0:.0f}s) sha256 {digest}")
    return digest
