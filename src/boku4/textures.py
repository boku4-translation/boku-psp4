"""`boku4 textures`: English overlays on the game's textures (D-018; format: docs/texture-format.md).

The Japanese stays. Each spec in `textures/<lang>/*.toml` names a texture and adds text on or next to the
drawing, fansub-style. Overlays are drawn onto the user's own texture at build time, so the repo holds only
strings, positions, fonts and (optionally) our own transparent PNG layers.

Two rules are checked on every build:
- an overlay stays inside its sprite's rectangle (which a spec may enlarge or move: `size`, `move`, `keep`);
- every pixel outside the overlay decodes exactly as before, for every sprite with its own palette.
Output is deterministic: no random numbers, stable orders, the pinned Pillow draws the glyphs.
"""

from __future__ import annotations

import functools
import hashlib
import html
import re
import struct
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from boku4 import config, tim2
from boku4 import containers as C

ROOT = config.ASSETS / "textures"
FONTS = config.ASSETS / "font" / "overlay"
OUT = config.WORK / "textures"
SS = 8                    # supersampling of the text layer
MODES = ("overlay", "replace", "skip")
TEXT_KEYS = {"text", "at", "font", "size", "weight", "color", "align", "outline", "outline_color", "glow",
             "glow_color", "shadow", "shadow_color", "plate", "plate_color", "plate_radius", "plate_feather",
             "rotate", "skew", "stretch", "spacing", "lead", "stack"}
ASSET_KEYS = {"id", "mode", "reason", "sprite", "palette", "move", "size", "keep", "text", "layer", "style", "note",
              "beside", "below", "gap", "clip", "bubble", "keys", "copy", "guide", "strip", "cells", "label", "panel", "patch",
              "tint", "grime", "light"}
PANEL_KEYS = {"sprites", "at", "wipe"}
GUIDE_KEYS = {"text", "icon", "plate", "right"}
LABEL_KEYS = {"text", "box"}
CELL_KEYS = {"texts", "step", "at"}
STRIP_W = 22              # the column of stacked letters next to a brush strip
STRIP_H = 224             # the tallest strip the sumo screens have room for
BUBBLE_KEYS = {"rect", "tail", "line", "fill", "ink"}
DIARY_ARCHIVES = ("system/diary_n.bin", "system/diary_dfi.bin")


class SpecError(ValueError):
    pass


@dataclass
class Asset:
    id: str
    mode: str
    sprite: int | None
    palette: int
    move: tuple[int, int] | None      # new atlas position of the sprite
    size: tuple[int, int] | None      # new size of the sprite
    keep: tuple[int, int]             # where the original drawing sits in the new rectangle
    texts: list[dict]
    layer: Path | None
    note: str
    reason: str
    grow: tuple[str, dict, float] | None = None       # ("beside" | "below", text element, gap)
    clip: dict | None = None          # how to tell the original outline (it goes) from the label (it stays)
    bubble: dict | None = None        # our own speech bubble, drawn under the original's kept part
    panel: dict | None = None         # a choice panel redrawn on the background its siblings share
    guide: dict | None = None         # a button guide redrawn: the original's button icon and our words
    guide_style: dict | None = None
    keys: list[str] | None = None     # a name key sheet: the character of each 16x16 cell, 10 per row
    key_style: dict | None = None
    copy: tuple = ()                  # key sheet cells taken from another cell of the original: (from, to)
    strip: str | None = None          # a vertical brush strip: English capitals stacked beside it (D-020.2)
    strip_style: dict | None = None
    patch: tuple | None = None        # rectangles of a sprite repainted in the colour of their top-left pixel
    label: dict | None = None         # a speech bubble's words, English only (D-022), fitted into a box
    label_style: dict | None = None
    cells: dict | None = None         # a row of equal cells (numerals), each widened for its own English
    cell_style: dict | None = None
    tint: tuple | None = None         # r, g, b multipliers for the layer: one hand-drawn layer in each variant's light
    grime: float = 0                  # 0-1: stains and specks on the overlay, so a new sign looks as old as the board
    light: float = 0                  # 0-1: the original's soft light and shade (its blurred brightness) on the overlay


@dataclass
class Texture:
    file: str                         # cdimg path
    child: list[int]                  # OFS3 child path inside the file
    height: int | None                # new picture height (grows downward)
    assets: list[Asset]
    spec: Path
    width: int | None = None          # new picture width, a power of two
    maps: list[str] = field(default_factory=list)      # more files with a byte copy of the same picture (map menus)
    fold: bool = False                # a 4 bpp picture twice as tall as allowed, stored as two layers of an 8 bpp one

    @property
    def name(self) -> str:
        return self.file + "".join(f"[{c}]" for c in self.child)


@dataclass
class Move:
    """A sprite of a window layout drawn somewhere else (research/textures.md "Window layouts")."""
    file: str
    child: list[int]
    sprite: tuple[int, int] | int     # (texture number, sprite), or the id of a sized record
    at: tuple[int, int]
    to: tuple[int, int]
    size: tuple[int, int] | None      # sized records: the new size (the old one is the sprite's)
    form: str = ""                    # "prepare" (bug sumo) or "eraser": see move_records
    maps: list[str] = field(default_factory=list)      # more files with a byte copy of the same layout


# ---------------------------------------------------------------- specs

def load(lang: str) -> list[Texture]:
    out: list[Texture] = []
    seen: set[str] = set()
    for path in sorted((ROOT / lang).glob("*.toml")):
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        styles = data.get("style", {})
        for t in data.get("texture", []):
            assets = [_asset(a, styles, path) for a in t.get("asset", [])]
            for k, a in enumerate(t.get("asset", [])):
                if a.get("panel"):
                    if bad := set(a["panel"]) - PANEL_KEYS:
                        raise SpecError(f"{path.name}: {a['id']}: unknown panel keys {sorted(bad)}")
                    if assets[k].mode != "replace":
                        raise SpecError(f"{path.name}: {a['id']}: panel is only for mode replace")
                    assets[k] = replace(assets[k], panel=a["panel"])
                if a.get("guide"):
                    if bad := set(a["guide"]) - GUIDE_KEYS:
                        raise SpecError(f"{path.name}: {a['id']}: unknown guide keys {sorted(bad)}")
                    if assets[k].mode != "replace":
                        raise SpecError(f"{path.name}: {a['id']}: guide is only for mode replace")
                    assets[k] = replace(assets[k], guide=a["guide"], guide_style=styles.get(a.get("style", ""), {}))
                if a.get("strip"):
                    assets[k] = replace(assets[k], strip=row_text(lang, a["strip"]), strip_style=styles[a["style"]])
                if a.get("patch"):
                    if assets[k].mode != "replace" or assets[k].size:
                        raise SpecError(f"{path.name}: {a['id']}: patch is only for mode replace, at the original size")
                    rects = a["patch"] if isinstance(a["patch"][0], list) else [a["patch"]]
                    assets[k] = replace(assets[k], patch=tuple(tuple(q) for q in rects))
                if a.get("label"):
                    if bad := set(a["label"]) - LABEL_KEYS:
                        raise SpecError(f"{path.name}: {a['id']}: unknown label keys {sorted(bad)}")
                    if assets[k].mode != "replace":
                        raise SpecError(f"{path.name}: {a['id']}: label is only for mode replace")
                    assets[k] = replace(assets[k], label=a["label"], label_style=styles[a["style"]])
                if a.get("cells"):
                    if bad := set(a["cells"]) - CELL_KEYS:
                        raise SpecError(f"{path.name}: {a['id']}: unknown cells keys {sorted(bad)}")
                    assets[k] = replace(assets[k], cells=a["cells"], cell_style=styles[a["style"]])
                if a.get("keys"):
                    if assets[k].mode != "replace":
                        raise SpecError(f"{path.name}: {a['id']}: keys is only for mode replace")
                    assets[k] = replace(assets[k], keys=_key_chars(lang), key_style=styles.get(a.get("style", ""), {}),
                                        copy=tuple(map(tuple, a.get("copy", []))))
            if t.get("strips"):            # every real sprite is a strip, its text the next item of a row list
                assets += _strip_run(lang, t, styles[t["style"]])
            for a in assets:
                if a.id in seen:
                    raise SpecError(f"{path.name}: asset id {a.id} used twice")
                seen.add(a.id)
            out.append(Texture(t["file"], list(t.get("child", [])), t.get("height"), assets, path, t.get("width"),
                               _copies(t), t.get("fold", False)))
    names = [t.name for t in out]
    for n in names:
        if names.count(n) > 1:
            raise SpecError(f"{n}: listed in two [[texture]] tables")
    return out


def _copies(t: dict) -> list[str]:
    """The other maps of a map-menu surface (`maps`, research/surfaces.md "Map menu lists"); its first map is `file`.
    A picture no text surface covers lists its other maps itself."""
    if not t.get("maps"):
        return []
    if isinstance(t["maps"], list):
        return [f"map_gz/M_{m}.bin.gz" for m in t["maps"]]
    from boku4 import systext
    files = [rel for rel, _ in systext.targets(f"{t['maps']}:{systext.BY_CODE[t['maps']].parts[0].children[0]:03d}:000")]
    if t["file"] != files[0]:
        raise SpecError(f"{t['file']}: the first map of {t['maps']} is {files[0]}")
    return files[1:]


@functools.cache
def _rows(lang: str) -> tuple[dict[str, str], dict[str, str]]:
    """English texts by id, and for a system id the first id with the same Japanese (the one the TSV lists)."""
    from boku4 import systext, translation
    texts = {r.id: r.text for r in translation.load(lang)}
    first: dict[tuple, str] = {}
    return texts, {i: first.setdefault((i.rsplit(":", 1)[0], *w), i) for i, w in systext.all_texts()}


def row_text(lang: str, text: str) -> str:
    """The words of a strip: a row id (its English), or plain words. Capitals (D-020.2); a hyphen would be a bar
    between two stacked letters, so it becomes a space."""
    if re.fullmatch(r"[A-Z]{4}:[0-9]{3}:[0-9]{3}", text):
        texts, same = _rows(lang)
        row = text if texts.get(text) else same.get(text, text)
        if not texts.get(row):
            raise SpecError(f"strip {text}: no English text")
        text = texts[row]
    return text.upper().replace("-", " ")


def _strip_run(lang: str, t: dict, style: dict) -> list[Asset]:
    """The strips of one move-name picture: sprite n shows item first + n; 8x8 sprites are empty."""
    code, child, first = t["strips"].split(":")
    out = []
    for i, s in enumerate(tim2.Picture(read(Texture(t["file"], list(t.get("child", [])), None, [], Path()))).sprites):
        if s.h > 8:
            row = f"{code}:{child}:{int(first) + i:03d}"
            out.append(Asset(f"strip-{Path(t['file']).stem}-{i}", "overlay", i, 0, None, None, (0, 0), [], None, "", "",
                             strip=row_text(lang, row), strip_style=style))
    return out


def strip_asset(a: Asset, w: int, h: int) -> Asset:
    """The asset with its size and its stacked English: as large as fits the Japanese's height, and a taller
    sprite only when the letters would get too small."""
    style = {**a.strip_style, "text": a.strip, "stack": True}
    for px, room in [(x / 2, h) for x in range(30, 21, -1)] + [(x / 2, max(h, STRIP_H)) for x in range(22, 13, -1)]:
        f = _font(style["font"], px, style.get("weight"))
        sp = float(style.get("spacing", 0))
        tall = wide = 0.0
        for ch in a.strip:
            if ch == " ":
                tall += 0.4 * px
                continue
            x0, y0, x1, y1 = f.getbbox(ch, anchor="ls")
            tall += (y1 - y0) / SS + sp
            wide = max(wide, (x1 - x0) / SS)
        if tall + 3 <= room:
            break
    else:
        raise SpecError(f"{a.id}: {a.strip!r} does not fit in {STRIP_H} px")
    t = {**style, "size": px, "stretch": min(float(style.get("stretch", 1)), (STRIP_W - 2) / wide),
         "at": [w + STRIP_W / 2, 2]}
    return replace(a, size=(w + STRIP_W, max(h, int(np.ceil(tall)) + 3)), texts=[*a.texts, t], strip=None)


def label_text(a: Asset, w: int, h: int) -> dict:
    """The text element of a label: broken at spaces and after hyphens so that it is as large as the box allows
    (at most the style's size), then centred. Line breaks in the text itself are kept instead."""
    x0, y0, x1, y1 = a.label.get("box", (0, 0, w, h))
    forced = "\n" in a.label["text"]
    parts = [p for p in re.split(r"(?<=\n)" if forced else r"(?<=-)|(?<= )", a.label["text"]) if p]
    best: tuple | None = None
    last = 1 << (len(parts) - 1)
    for cut in range(last - 1 if forced else 0, last):
        rows = [parts[0]]
        for k, p in enumerate(parts[1:]):
            if cut >> k & 1:
                rows.append(p)
            else:
                rows[-1] += p
        if len(rows) > 3:
            continue
        text = "\n".join(r.strip() for r in rows)
        for half in range(round(2 * float(a.label_style["size"])), 15, -1):
            t = {**a.label_style, "text": text, "size": half / 2, "lead": half / 2 * 0.95}
            if text_width(t) <= x1 - x0 and t["lead"] * (len(rows) - 1) + t["size"] * 0.95 <= y1 - y0:
                if best is None or (half, -len(rows), -text_width(t)) > best[0]:      # fewer rows, then the even break
                    best = (half, -len(rows), -text_width(t)), t, len(rows)
                break
    if best is None:
        raise SpecError(f"{a.id}: {a.label['text']!r} does not fit")
    _, t, n = best
    return {**t, "align": "center", "at": [(x0 + x1) / 2, (y0 + y1) / 2 - t["lead"] * (n - 1) / 2 + t["size"] * 0.33]}


def cells_asset(a: Asset, w: int, h: int) -> Asset:
    """The asset with its size and the texts of its cells; cell n of the original moves to n * step."""
    n, step = len(a.cells["texts"]), a.cells["step"]
    if w % n or step < w // n:
        raise SpecError(f"{a.id}: {n} cells of {w / n} px do not go into steps of {step}")
    x, y = a.cells["at"]
    texts = [{**a.cell_style, "align": "center", "text": s, "at": [i * step + x, y]}
             for i, s in enumerate(a.cells["texts"])]
    return replace(a, size=(n * step, h), texts=[*a.texts, *texts])


def _key_chars(lang: str) -> list[str]:
    """The character of each name key index, from the NENT key rows (the table the save title uses too)."""
    from boku4 import latinfont, translation
    slots = translation.name_slots(lang, latinfont.load_charmap())
    if slots is None:
        raise SpecError("the NENT key rows are not all translated")
    return [b.decode("utf-8") for b in slots]


def key_layer(a: Asset, orig: np.ndarray) -> np.ndarray:
    """The whole key sheet, premultiplied: our characters, and the original's cells where they do not change
    (the class digits and letters, indices 0-19) or where `copy` moves them."""
    h, w = orig.shape[:2]
    src = orig.astype(np.float32) / 255
    src[..., :3] *= src[..., 3:]
    out = np.zeros_like(src)
    moved = {to: frm for frm, to in a.copy}

    def cell(i):
        y, x = i // 10 * 16, i % 10 * 16
        return slice(y, y + 16), slice(x, x + 16)

    for i, ch in enumerate(a.keys):
        if i < 20 or i in moved:
            out[cell(i)] = src[cell(moved.get(i, i))]
        elif ch.strip():
            t = {"align": "center", "at": [8, 11.8], **a.key_style, "text": ch}
            for size in (t["size"], t["size"] - 2, t["size"] - 4, t["size"] - 5):     # accented capitals are taller
                try:
                    out[cell(i)] = draw_text({**t, "size": size}, 16, 16)
                    break
                except SpecError as e:
                    err = e
            else:
                raise SpecError(f"{a.id}: key {i}: {err}")
    return out


def _guide_text(a: Asset, room: float | None) -> tuple[dict, float]:
    """The words' text element and width; on a plate (`room`) they are narrowed, to 80% at most."""
    t = {**a.guide_style, "text": a.guide["text"], "align": "left"}
    w = text_width(t)
    if room is not None and w > room:
        if w * 0.8 > room:
            raise SpecError(f"{a.id}: {t['text']!r} is {w:.0f} px, the plate has {room:.0f}")
        t["stretch"] = float(t.get("stretch", 1)) * room / w
        w = room
    return t, w


def guide_size(a: Asset, w: int, h: int) -> tuple[int, int]:
    """A guide without a plate may need more width than the Japanese."""
    if a.guide.get("plate"):
        return w, h
    x0, x1 = a.guide.get("icon", (0, 17))
    tw = _guide_text(a, None)[1]
    return max(w, int(np.ceil((0 if a.guide.get("right") else x1) + tw + (x1 - x0 + 3 if a.guide.get("right") else 1)))), h


def guide_layer(a: Asset, orig: np.ndarray, w: int, h: int) -> np.ndarray:
    """The whole guide, premultiplied: the original's button icon (columns `icon`), our words, and the original's
    plate rebuilt from one of its clean columns. The group is centred on a plate; without one the icon stays."""
    src = orig.astype(np.float32) / 255
    src[..., :3] *= src[..., 3:]
    out = np.zeros((h, w, 4), np.float32)
    x0, x1 = a.guide.get("icon", (0, 17))
    iw = x1 - x0
    left, right = 0, w
    if a.guide.get("plate"):
        flat = np.nonzero(orig[h // 2, :, 3] >= 110)[0]          # the plate fades out at both ends
        left, right = int(flat[0]), int(flat[-1])
        out[:, :orig.shape[1]] = src
        col = int(flat[np.argmin(orig[:, flat, 3].astype(int).sum(0))])      # no ink, no shadow: the least opaque
        out[:, left:right + 1] = src[:, col:col + 1]
    gap = 2 if a.guide.get("plate") else 0
    t, tw = _guide_text(a, right - left - iw - gap if a.guide.get("plate") else None)
    if a.guide.get("plate"):
        ix = left + max(0, round((right + 1 - left - iw - gap - tw) / 2))
        tx = ix + iw + gap
        if a.guide.get("right"):
            tx, ix = ix, ix + gap + int(np.ceil(tw))
    else:
        ix, tx = x0, x1
        if a.guide.get("right"):
            ix = w - iw
            tx = max(0.0, ix - tw - 2)
    out[:, ix:ix + iw] = src[:, x0:x1]
    text = draw_text({**t, "at": [tx + float(t.get("outline", 0)), h / 2 + float(t["size"]) * 0.33]}, w, h)
    return text + out * (1 - text[..., 3:])


def panel_background(imgs: list[np.ndarray]) -> np.ndarray:
    """The background that same-sized panels with different lettering share, RGBA8. Lettering and its shadow differ
    from panel to panel, the background does not: per pixel the colour most panels agree on, the brighter one on a
    tie (a shadow is darker). A pixel no two panels agree on takes the colour its neighbours in the row suggest."""
    st = np.stack(imgs).astype(int)
    near = (np.abs(st[:, None] - st[None]).max(4) <= 10)              # (n, n, h, w): which panels agree
    grey = st[..., :3].min(3) > 0.3 * np.maximum(st[..., :3].max(3), 1)   # white lettering, whole or half
    votes = np.where(grey, -1, near.sum(1))
    score = votes * 1000 + st[..., :3].sum(3)
    pick = score.argmax(0)
    bg = np.take_along_axis(st, pick[None, ..., None].repeat(4, 3), 0)[0]
    best = np.take_along_axis(votes, pick[None], 0)[0]
    for _ in range(2):              # lone dark or light points: shadows that two labels cast on the same pixel
        pad = np.pad(bg, ((1, 1), (1, 1), (0, 0)), "edge")
        around = np.stack([pad[1 + dy:pad.shape[0] - 1 + dy, 1 + dx:pad.shape[1] - 1 + dx] for dx in (-1, 1) for dy in (0,)])
        ref = around.max(0)
        off = (best < 3) | (best < 6) & (bg[..., 0] < ref[..., 0] - 20)
        bg = np.where(off[..., None], ref, bg)
    return bg.astype(np.uint8)


def panel_layer(a: Asset, orig: np.ndarray, imgs: list[np.ndarray], text: np.ndarray) -> np.ndarray:
    """The panel (or a strip of it, at `at`) with the parts in `wipe` (default: all) back to the background, and our
    text over it; premultiplied."""
    h, w = orig.shape[:2]
    bg = panel_background(imgs)
    x, y = a.panel.get("at", (0, 0))
    out = orig.copy()
    for x0, y0, x1, y1 in a.panel.get("wipe", [(0, 0, w, h)]):
        out[y0:y1, x0:x1] = bg[y + y0:y + y1, x + x0:x + x1]
    f = out.astype(np.float32) / 255
    f[..., :3] *= f[..., 3:]
    return text + f * (1 - text[..., 3:])


def load_moves(lang: str) -> list[Move]:
    return [Move(m["file"], list(m["child"]), tuple(m["sprite"]) if isinstance(m["sprite"], list) else m["sprite"],
                 tuple(m["at"]), tuple(m.get("to", m["at"])), tuple(m["size"]) if "size" in m else None,
                 m.get("form", ""), _copies(m))
            for path in sorted((ROOT / lang).glob("*.toml"))
            for m in tomllib.loads(path.read_text(encoding="utf-8")).get("layout", [])]


def move_records(b: bytes, moves: list[Move]) -> bytes:
    """A window layout (16-byte records: s16 kind, u8 sprite, u8 texture, s16 x, y, ...) with the records moved.
    A button guide has a black twin one pixel right and down; it moves along. Sized records (s16 id, 0, x, y, w, h,
    ...) do not read the size from the BUV table, so a grown sprite needs its size here."""
    out = bytearray(b)
    for m in moves:
        n = 0
        if m.form:                         # 16-byte records with the (texture, sprite) pair as below, then s16 x, y
            at, pair = {"prepare": (1, "<BB"), "eraser": (8, "<hh")}[m.form]
            xy = {"prepare": 4, "eraser": 12}[m.form]
            for o in range(0, len(b) - 15, 16):
                if struct.unpack_from(pair, b, o + at) == m.sprite and struct.unpack_from("<hh", b, o + xy) == m.at:
                    struct.pack_into("<hh", out, o + xy, *m.to)
                    n += 1
            if not n:
                raise SpecError(f"{m.file}{m.child}: no layout record of sprite {m.sprite} at {m.at}")
            continue
        if isinstance(m.sprite, int):
            for o in range(0, len(b) - 15, 4):
                if struct.unpack_from("<4h", b, o) == (m.sprite, 0, *m.at):
                    struct.pack_into("<2h", out, o + 4, *m.to)
                    if m.size:
                        struct.pack_into("<2h", out, o + 8, *m.size)
                    n += 1
        for o in range(0, len(b) - 7, 16) if not n else ():
            spr, tex, x, y = struct.unpack_from("<BBhh", b, o + 2)
            if isinstance(m.sprite, int):
                break
            main = (tex, spr) == m.sprite and (x, y) == m.at
            if main or (spr == m.sprite[1] and (x, y) == (m.at[0] + 1, m.at[1] + 1)):
                struct.pack_into("<hh", out, o + 4, x + m.to[0] - m.at[0], y + m.to[1] - m.at[1])
                n += main
        if not n:
            raise SpecError(f"{m.file}{m.child}: no layout record of sprite {m.sprite} at {m.at}")
    return bytes(out)


def _asset(a: dict, styles: dict, path: Path) -> Asset:
    where = f"{path.name}: {a.get('id', '?')}"
    if bad := set(a) - ASSET_KEYS:
        raise SpecError(f"{where}: unknown keys {sorted(bad)}")
    mode = a.get("mode", "overlay")
    if mode not in MODES:
        raise SpecError(f"{where}: mode {mode!r}")
    if mode != "overlay" and not a.get("reason"):
        raise SpecError(f"{where}: mode {mode} needs a reason")
    texts = []
    for t in a.get("text", []):
        merged = {**styles.get(t.get("style", a.get("style", "")), {}), **{k: v for k, v in t.items() if k != "style"}}
        if bad := set(merged) - TEXT_KEYS:
            raise SpecError(f"{where}: unknown text keys {sorted(bad)}")
        texts.append(merged)
    layer_path = path.parent / a["layer"] if a.get("layer") else None
    grow = None
    for side in ("beside", "below"):
        if side in a:
            if grow or "size" in a:
                raise SpecError(f"{where}: one of beside, below and size")
            grow = side, {**styles.get(a.get("style", ""), {}), "text": a[side]}, float(a.get("gap", 1))
    if bad := set(a.get("bubble", {})) - BUBBLE_KEYS:
        raise SpecError(f"{where}: unknown bubble keys {sorted(bad)}")
    return Asset(a["id"], mode, a.get("sprite"), a.get("palette", 0), tuple(a["move"]) if "move" in a else None,
                 tuple(a["size"]) if "size" in a else None, tuple(a.get("keep", (0, 0))), texts, layer_path,
                 a.get("note", ""), a.get("reason", ""), grow, a.get("clip"), a.get("bubble"),
                 tint=tuple(float(v) for v in a["tint"]) if "tint" in a else None,
                 grime=float(a.get("grime", 0)), light=float(a.get("light", 0)))


def _noise(h: int, w: int, cell: float, rng: np.random.Generator) -> np.ndarray:
    """Smooth value noise in 0-1: a random grid of about `cell` pixels, scaled up bicubically."""
    g = rng.random((max(2, round(h / cell) + 2), max(2, round(w / cell) + 2))).astype(np.float32)
    im = Image.fromarray(g, "F").resize((w + 2 * round(cell), h + 2 * round(cell)), Image.Resampling.BICUBIC)
    return np.clip(np.asarray(im)[round(cell):round(cell) + h, round(cell):round(cell) + w], 0, 1)


def grime_layer(ov: np.ndarray, k: float, seed: str) -> np.ndarray:
    """The premultiplied overlay aged by k: broad stains that darken and yellow it, and dark specks.
    Seeded by the asset id, so a build is repeatable."""
    if k <= 0:
        return ov
    h, w = ov.shape[:2]
    rng = np.random.default_rng(int(hashlib.sha1(seed.encode()).hexdigest()[:8], 16))
    stain = np.clip((_noise(h, w, 9, rng) * 0.6 + _noise(h, w, 3, rng) * 0.4 - 0.35) / 0.65, 0, 1)
    speck = (rng.random((h, w)) > 1 - 0.08 * k).astype(np.float32) * 0.5
    dark = 1 - k * (0.55 * stain + speck)
    out = ov.copy()
    out[..., 0] *= dark
    out[..., 1] *= dark * (1 - 0.06 * k * stain)
    out[..., 2] *= dark * (1 - 0.16 * k * stain)
    return out


def light_layer(ov: np.ndarray, base: np.ndarray, k: float) -> np.ndarray:
    """The premultiplied overlay in the original's light: its brightness blurred past the size of the lettering,
    relative to the average under the overlay, applied with strength k."""
    if k <= 0:
        return ov
    h, w = ov.shape[:2]
    lum = (base[..., :3] @ np.array([0.299, 0.587, 0.114], np.float32)) * (base[..., 3] > 0)
    im = Image.fromarray(np.clip(lum * 255, 0, 255).astype(np.uint8))
    soft = np.asarray(im.filter(ImageFilter.GaussianBlur(max(h, w) / 5)), np.float32) / 255
    under = ov[..., 3] > 0
    if not under.any():
        return ov
    ratio = soft / max(float(soft[under].mean()), 1e-3)
    out = ov.copy()
    out[..., :3] = np.minimum(out[..., :3] * (1 + k * (ratio[..., None] - 1)), out[..., 3:])
    return out


# ---------------------------------------------------------------- the text layer

def rgba(v: str | list | None, default=(255, 255, 255, 255)) -> tuple[int, int, int, int]:
    if v is None:
        return default
    if isinstance(v, str):
        h = v.lstrip("#")
        v = [int(h[i:i + 2], 16) for i in range(0, len(h), 2)]
    v = list(v)
    return tuple(v + [255] * (4 - len(v)))      # type: ignore[return-value]


def _font(name: str, px: float, weight: int | None) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FONTS / f"{name}.ttf"), round(px * SS), layout_engine=ImageFont.Layout.BASIC)
    if weight is not None:
        f.set_variation_by_axes([weight])
    return f


def _line(d: ImageDraw.ImageDraw, xy: tuple[float, float], s: str, font, spacing: float, stroke: int) -> None:
    x, y = xy
    if not spacing:
        d.text((x, y), s, fill=255, font=font, anchor="ls", stroke_width=stroke)
        return
    for ch in s:
        d.text((x, y), ch, fill=255, font=font, anchor="ls", stroke_width=stroke)
        x += font.getlength(ch) + spacing * SS


def _width(s: str, font, spacing: float) -> float:
    if not spacing:
        return font.getlength(s)
    return sum(font.getlength(c) for c in s) + spacing * SS * max(0, len(s) - 1)


def _stack(d: ImageDraw.ImageDraw, xy: tuple[float, float], s: str, font, spacing: float, stroke: int) -> None:
    """Upright letters one under the other, each centred on x and packed by its own ink height; y is the top.
    A space leaves 0.4 of the font size."""
    x, y = xy
    for ch in s:
        if ch == " ":
            y += font.size * 0.4
            continue
        x0, y0, x1, y1 = font.getbbox(ch, anchor="ls")
        d.text((x - (x0 + x1) / 2, y - y0), ch, fill=255, font=font, anchor="ls", stroke_width=stroke)
        y += y1 - y0 + spacing * SS


def _over(dst: np.ndarray, color: tuple[int, int, int, int], mask: Image.Image) -> None:
    """Draw `color` through `mask` over the premultiplied float layer `dst`."""
    a = np.asarray(mask, np.float32)[..., None] / 255 * (color[3] / 255)
    src = np.array([*color[:3], 255], np.float32) / 255
    dst[...] = src * a + dst * (1 - a)


def text_box(t: dict, w: int, h: int) -> tuple[int, int, int, int]:
    """The part of a w x h rectangle an upright text and its plate can reach, with room to spare."""
    tw, px, (ax, ay) = text_width(t), float(t.get("size", 10)), t["at"]
    x0 = ax - {"left": 0, "center": tw / 2, "right": tw}[t.get("align", "left")]
    y1 = ay + float(t.get("lead", px * 1.05)) * t["text"].count("\n") + px
    px0, py0, px1, py1 = t.get("plate") or (x0, ay, x0, ay)
    pad = 16
    return (max(0, int(min(x0, px0)) - pad), max(0, int(min(ay - 1.5 * px, py0)) - pad),
            min(w, int(max(x0 + tw, px1)) + pad), min(h, int(max(y1, py1)) + pad))


def draw_text(t: dict, w: int, h: int) -> np.ndarray:
    """`_draw_text`; on a big rectangle only the text's own area is drawn (the result is the same)."""
    if w * h < 20000 or t.get("rotate") or t.get("skew") or t.get("stack"):
        return _draw_text(t, w, h)
    x0, y0, x1, y1 = text_box(t, w, h)
    if x1 <= x0 or y1 <= y0:
        raise SpecError(f"{t['text']!r} is outside its {w}x{h} rectangle")
    part = {**t, "at": [t["at"][0] - x0, t["at"][1] - y0]}
    if t.get("plate") is not None:
        a, b, c, d = t["plate"]
        part["plate"] = [a - x0, b - y0, c - x0, d - y0]
    out = np.zeros((h, w, 4), np.float32)
    out[y0:y1, x0:x1] = _draw_text(part, x1 - x0, y1 - y0)
    return out


def _draw_text(t: dict, w: int, h: int) -> np.ndarray:
    """One text element as a premultiplied (h, w, 4) float layer at 1x; raises if it leaves the rectangle."""
    px = float(t.get("size", 10))
    font = _font(t["font"], px, t.get("weight"))
    spacing, lead = float(t.get("spacing", 0)), float(t.get("lead", px * 1.05))
    align, stretch = t.get("align", "left"), float(t.get("stretch", 1))
    lines = t["text"].split("\n")
    # Ink that leaves the sprite must be seen, so there is a margin. A turned text gets one that holds the whole
    # unrotated line: ink cut at the canvas edge before the rotation would vanish silently.
    m = 24
    if abs(float(t.get("rotate", 0))) > 10:
        m += int(max(max(_width(x, font, spacing) for x in lines) / SS, lead * len(lines)) + px)
    W, H = (w + 2 * m) * SS, (h + 2 * m) * SS
    ax, ay = ((v + m) * SS for v in t["at"])        # anchor: x of the alignment edge, baseline of line 1

    def mask(grow: float) -> Image.Image:
        im = Image.new("L", (W, H))
        d = ImageDraw.Draw(im)
        if t.get("stack"):
            _stack(d, (ax, ay), t["text"], font, spacing, round(grow * SS))
            return im
        for i, s in enumerate(lines):
            lw = _width(s, font, spacing)
            x = ax - {"left": 0, "center": lw / 2, "right": lw}[align]
            _line(d, (x, ay + i * lead * SS), s, font, spacing, round(grow * SS))
        return im

    def place(im: Image.Image) -> Image.Image:
        if stretch != 1 or t.get("skew"):
            k = float(t.get("skew", 0))             # x shift per unit of height, to the right going up
            im = im.transform((W, H), Image.Transform.AFFINE,       # output (x, y) -> input, around the anchor
                              (1 / stretch, k / stretch, ax - ax / stretch - k * ay / stretch, 0, 1, 0),
                              Image.Resampling.BICUBIC)
        if t.get("rotate"):
            im = im.rotate(float(t["rotate"]), Image.Resampling.BICUBIC, center=(ax, ay))
        return im

    dst = np.zeros((H, W, 4), np.float32)
    if t.get("plate") is not None:
        x0, y0, x1, y1 = (v * SS for v in t["plate"])       # left, top, right, bottom in sprite pixels
        p = Image.new("L", (W, H))
        ImageDraw.Draw(p).rounded_rectangle((x0 + m * SS, y0 + m * SS, x1 + m * SS - 1, y1 + m * SS - 1),
                                            float(t.get("plate_radius", 2)) * SS, fill=255)
        if t.get("plate_feather"):
            p = p.filter(ImageFilter.GaussianBlur(float(t["plate_feather"]) * SS))
        _over(dst, rgba(t.get("plate_color"), (0, 0, 0, 160)), p)
    if t.get("glow"):
        g = place(mask(float(t["glow"]))).filter(ImageFilter.GaussianBlur(float(t["glow"]) * SS * 0.6))
        _over(dst, rgba(t.get("glow_color"), (0, 0, 0, 255)), g)
    if t.get("shadow"):
        sx, sy = t["shadow"]
        s = ImageChops.offset(place(mask(float(t.get("outline", 0)))), round(sx * SS), round(sy * SS))
        _over(dst, rgba(t.get("shadow_color"), (0, 0, 0, 200)), s)
    if t.get("outline"):
        _over(dst, rgba(t.get("outline_color"), (0, 0, 0, 255)), place(mask(float(t["outline"]))))
    _over(dst, rgba(t.get("color")), place(mask(0)))
    small = dst.reshape(h + 2 * m, SS, w + 2 * m, SS, 4).mean(axis=(1, 3))
    outside = small[..., 3].copy()
    outside[m:m + h, m:m + w] = 0
    if outside.max() > 0.12:
        ys, xs = np.nonzero(outside > 0.12)
        raise SpecError(f"{t['text']!r} leaves its {w}x{h} rectangle (ink x {xs.min() - m}..{xs.max() - m}, "
                        f"y {ys.min() - m}..{ys.max() - m})")
    if small[0].any() or small[-1].any() or small[:, 0].any() or small[:, -1].any():
        raise SpecError(f"{t['text']!r} is cut off far outside its {w}x{h} rectangle")
    out = small[m:m + h, m:m + w].copy()
    out[out[..., 3] < 0.02] = 0
    return out


def text_width(t: dict) -> float:
    """Widest row of a text element in pixels, stretched, outline included."""
    font = _font(t["font"], float(t.get("size", 10)), t.get("weight"))
    w = max(_width(x, font, float(t.get("spacing", 0))) for x in t["text"].split("\n")) / SS
    return w * float(t.get("stretch", 1)) + 2 * float(t.get("outline", 0)) + max(0.0, *t.get("shadow", (0, 0)))


def grown(a: Asset, w: int, h: int) -> Asset:
    """The asset with the size and the text its `beside`/`below` asks for, from its w x h original sprite."""
    if not a.grow:
        return a
    side, t, gap = a.grow
    px, edge = float(t.get("size", 10)), float(t.get("outline", 0))
    tw = text_width(t)
    lead = float(t.get("lead", px * 1.05))
    if side == "beside":
        t = {**t, "align": "left", "at": t.get("at", [w + gap + edge, h / 2 + px * 0.33])}
        size = w + int(np.ceil(gap + tw)) + 1, h
        keep = a.keep
    else:
        n = t["text"].count("\n") + 1
        nw = max(w, int(np.ceil(tw)) + 2)
        t = {**t, "align": "center", "at": [nw / 2, h + gap + px * 0.75]}
        size = nw, h + int(np.ceil(gap + lead * (n - 1) + px * 1.05))
        keep = (nw - w) // 2, 0
    return replace(a, size=size, keep=keep, texts=[*a.texts, t], grow=None)


def draw_bubble(b: dict, w: int, h: int) -> np.ndarray:
    """A speech bubble: an ellipse in `rect` joined with the polygon `tail`, outlined `line` px inside."""
    x0, y0, x1, y1 = b["rect"]
    line = float(b.get("line", 1.5))
    out = np.zeros((h * SS, w * SS, 4), np.float32)
    full = Image.new("L", (w * SS, h * SS))
    d = ImageDraw.Draw(full)
    d.ellipse((x0 * SS, y0 * SS, x1 * SS - 1, y1 * SS - 1), fill=255)
    if b.get("tail"):
        d.polygon([(x * SS, y * SS) for x, y in b["tail"]], fill=255)
    inner = full
    for _ in range(round(line * SS)):          # 1 px of the supersampled mask per step
        inner = ImageChops.darker(ImageChops.offset(inner, 1, 0), ImageChops.darker(
            ImageChops.offset(inner, -1, 0), ImageChops.darker(
                ImageChops.offset(inner, 0, 1), ImageChops.darker(ImageChops.offset(inner, 0, -1), inner))))
    _over(out, rgba(b.get("ink"), (0, 0, 0, 255)), full)
    _over(out, rgba(b.get("fill"), (255, 255, 255, 255)), inner)
    return out.reshape(h, SS, w, SS, 4).mean(axis=(1, 3))


def layer(a: Asset, w: int, h: int) -> np.ndarray:
    """The asset's overlay, premultiplied float (h, w, 4)."""
    out = np.zeros((h, w, 4), np.float32)
    if a.bubble:
        out = draw_bubble(a.bubble, w, h)
    if a.layer:
        im = np.asarray(Image.open(a.layer).convert("RGBA"), np.float32) / 255
        if im.shape[:2] != (h, w):
            raise SpecError(f"{a.id}: layer {a.layer.name} is {im.shape[1]}x{im.shape[0]}, not {w}x{h}")
        if a.tint:
            im[..., :3] = np.minimum(im[..., :3] * np.asarray(a.tint, np.float32), 1)
        im[..., :3] *= im[..., 3:]
        out = im + out * (1 - im[..., 3:])
    for t in a.texts:
        try:
            s = draw_text(t, w, h)
        except SpecError as e:
            raise SpecError(f"{a.id}: {e}") from None
        out = s + out * (1 - s[..., 3:])
    return out


# ---------------------------------------------------------------- palette-safe encoding

def _premul(c: np.ndarray) -> np.ndarray:
    """(n, 4) RGBA8 -> the colour seen over black and over white (n, 6): equal rows look equal everywhere."""
    f = c.astype(np.float32) / 255
    k = f[:, :3] * f[:, 3:]
    return np.concatenate([k, k + (1 - f[:, 3:])], 1)


def _reduce(colours: np.ndarray, counts: np.ndarray, n: int) -> np.ndarray:
    """At most n representative RGBA8 colours: farthest-point seeds, then weighted k-means. Deterministic."""
    if len(colours) <= n:
        return colours
    pts = _premul(colours)
    seeds = [int(np.argmax(counts))]
    d = ((pts - pts[seeds[0]]) ** 2).sum(1)
    while len(seeds) < n:
        seeds.append(int(np.argmax(d * np.sqrt(counts))))
        d = np.minimum(d, ((pts - pts[seeds[-1]]) ** 2).sum(1))
    cen = pts[seeds].copy()
    for _ in range(12):
        lab = ((pts[:, None] - cen[None]) ** 2).sum(2).argmin(1)
        for k in range(n):
            sel = lab == k
            if sel.any():
                cen[k] = np.average(pts[sel], axis=0, weights=counts[sel])
    best = ((pts[:, None] - cen[None]) ** 2).sum(2).argmin(0)      # back to real colours: nearest to each centre
    return np.unique(colours[best], axis=0)


def _outline(img: np.ndarray, clip: dict, others: list[np.ndarray]) -> np.ndarray:
    """Pixels of a speech bubble that its redrawn copy replaces: the white fill, the outline and the tail. The
    label inside is left whole. The outline lies outside the ellipse in the box `oval` and, where a label
    reaches past that ellipse, is what `others` (bubbles of the same shape, other labels) all but one show too."""
    if "ink" in clip:                  # everything goes but the drawing in this colour and its 1 px border
        ink = np.abs(img[..., :3].astype(int) - rgba(clip["ink"])[:3]).max(2) < 100
        if "box" in clip:
            x0, y0, x1, y1 = clip["box"]
            ys, xs = np.mgrid[:img.shape[0], :img.shape[1]]
            ink &= (xs >= x0) & (xs < x1) & (ys >= y0) & (ys < y1)
        return ~np.asarray(Image.fromarray(ink).convert("L").filter(ImageFilter.MaxFilter(3))).astype(bool)
    x0, y0, x1, y1 = clip["oval"]
    ys, xs = np.mgrid[:img.shape[0], :img.shape[1]] + 0.5
    out = ((xs - (x0 + x1) / 2) / ((x1 - x0) / 2)) ** 2 + ((ys - (y0 + y1) / 2) / ((y1 - y0) / 2)) ** 2 > 1
    if others:
        same = sum((np.abs(o.astype(int) - img).max(2) < 100).astype(int) for o in others)
        out &= same >= len(others) - 1
    return out | (img[..., :3].min(2) > 250) & (img[..., 3] > 250)


class Editor:
    """Applies a texture spec to one picture."""

    def __init__(self, pic: tim2.Picture, tex: Texture):
        self.pic, self.tex = pic, tex
        self.sprites = list(pic.sprites)
        h = tex.height or pic.h
        self.w = tex.width or pic.w
        self.index = np.zeros((h, self.w), np.uint8)
        self.index[:pic.h, :pic.w] = pic.index
        self.clut = pic.clut.copy()
        self.changed = np.zeros((h, self.w), bool)       # overlay pixels, in the new atlas
        self.kept: dict[int, tuple[int, int]] = {}      # sprite -> keep offset
        self.cut: dict[int, list[tuple[int, int, int]]] = {}    # sprite -> columns (from, width, to) of its cells
        self.report: list[str] = []

    # -- layout

    def pieces(self, i: int, s: tim2.Sprite) -> list[tuple[int, int, int]]:
        """Where the columns of the original drawing go: (from, width, to)."""
        return self.cut.get(i, [(0, s.w, 0)])

    def transparent(self, p: int) -> int:
        zero = np.nonzero(self.pic.palette(p)[:, 3] == 0)[0]
        if not len(zero):
            raise SpecError(f"{self.tex.name}: palette {p} has no transparent colour; the sprite cannot grow")
        return int(zero[0])

    def pack(self) -> None:
        """Atlas places for grown sprites without `move`: where they are if there is room, else the first free
        spot; when there is none, every sprite of the picture may move."""
        old = self.pic.sprites
        assets = self.tex.assets
        for k, a in enumerate(assets):
            if a.guide:
                s = old[a.sprite]
                if guide_size(a, s.w, s.h) != (s.w, s.h):
                    assets[k] = a = replace(a, size=guide_size(a, s.w, s.h))
            if a.strip:
                assets[k] = a = strip_asset(a, old[a.sprite].w, old[a.sprite].h)
            if a.label:
                assets[k] = a = replace(a, texts=[*a.texts, label_text(a, *(a.size or (old[a.sprite].w, old[a.sprite].h)))],
                                        label=None)
            if a.cells:
                assets[k] = a = cells_asset(a, old[a.sprite].w, old[a.sprite].h)
            if a.grow:
                if a.sprite is None:
                    raise SpecError(f"{a.id}: only a BUV sprite can grow")
                assets[k] = grown(a, old[a.sprite].w, old[a.sprite].h)
        auto = [a for a in assets if a.mode != "skip" and a.size and not a.move]
        if not auto:
            return
        fixed = {a.sprite for a in assets if a.mode != "skip" and a.move}

        def attempt(free: dict[int, tuple[int, int]], stay: bool) -> dict[int, tuple[int, int]] | None:
            occ = np.zeros(self.index.shape, bool)
            for i, o in enumerate(old):
                if i in free:
                    continue
                a = next((a for a in assets if a.sprite == i and i in fixed), None)
                x, y = a.move if a else (o.x, o.y)
                w, h = (a.size or (o.w, o.h)) if a else (o.w, o.h)
                occ[y:y + h, x:x + w] = True
            got: dict[int, tuple[int, int]] = {}
            H, W = occ.shape
            for i, (w, h) in sorted(free.items(), key=lambda f: (-f[1][1], -f[1][0], f[0])):
                spots = [(old[i].x, old[i].y)] if stay else []
                spots += [(x, y) for y in range(0, H - h + 1, 2) for x in range(0, W - w + 1, 2)]
                for x, y in spots:         # one empty pixel around: the game may filter
                    if self.tex.fold and y < 512 < y + h:
                        continue
                    if x + w <= W and y + h <= H and not occ[max(0, y - 1):y + h + 1, max(0, x - 1):x + w + 1].any():
                        break
                else:
                    return None
                got[i] = (x, y)
                occ[y:y + h, x:x + w] = True
            return got

        free = {a.sprite: a.size for a in auto}
        got = attempt(free, True)
        if got is None:
            rest = {i: (s.w, s.h) for i, s in enumerate(old) if i not in free and i not in fixed}
            got = attempt({**free, **rest}, False)
            if got is None:
                raise SpecError(f"{self.tex.name}: no room in the {self.w}x{len(self.index)} picture for "
                                + ", ".join(a.id for a in auto))
            self.shifted = {i: got[i] for i in rest}
        for k, a in enumerate(assets):
            if a in auto:
                assets[k] = replace(a, move=got[a.sprite])

    def relayout(self) -> None:
        self.shifted: dict[int, tuple[int, int]] = {}
        self.pack()
        old = self.pic.sprites
        moved = [a for a in self.tex.assets if a.mode != "skip" and (a.move or a.size)]
        for a in moved:
            if a.sprite is None:
                raise SpecError(f"{a.id}: only a BUV sprite can move or grow")
            s = old[a.sprite]
            x, y = a.move or (s.x, s.y)
            w, h = a.size or (s.w, s.h)
            if x < 0 or y < 0 or x + w > self.w or y + h > len(self.index):
                raise SpecError(f"{a.id}: {x},{y} {w}x{h} is outside the {self.w}x{len(self.index)} picture")
            if a.keep[0] < 0 or a.keep[1] < 0 or a.keep[0] + s.w > w or a.keep[1] + s.h > h:
                raise SpecError(f"{a.id}: the original {s.w}x{s.h} does not fit in {w}x{h} at {a.keep}")
            self.sprites[a.sprite] = replace(s, x=x, y=y, w=w, h=h)
            self.kept[a.sprite] = a.keep
        for i, (x, y) in self.shifted.items():
            self.sprites[i] = replace(old[i], x=x, y=y)
        for a in moved:  # nothing else may live where a sprite now is
            n = self.sprites[a.sprite]
            for j, o in enumerate(self.sprites):
                if j != a.sprite and n.x < o.x + o.w and o.x < n.x + n.w and n.y < o.y + o.h and o.y < n.y + n.h:
                    raise SpecError(f"{a.id}: its rectangle overlaps sprite {j} ({o.x},{o.y} {o.w}x{o.h})")
        for i in [a.sprite for a in moved] + list(self.shifted):
            s = old[i]
            self.index[s.y:s.y + s.h, s.x:s.x + s.w] = self.transparent(self.pic.sprite_palette(s))
        for i in self.shifted:
            s, n = old[i], self.sprites[i]
            self.index[n.y:n.y + n.h, n.x:n.x + n.w] = self.pic.index[s.y:s.y + s.h, s.x:s.x + s.w]
        for a in moved:
            s, n = old[a.sprite], self.sprites[a.sprite]
            self.index[n.y:n.y + n.h, n.x:n.x + n.w] = self.transparent(self.pic.sprite_palette(s))
            if a.cells:
                cw, step = s.w // len(a.cells["texts"]), a.cells["step"]
                self.cut[a.sprite] = [(i * cw, cw, i * step) for i in range(len(a.cells["texts"]))]
            kx, ky = n.x + a.keep[0], n.y + a.keep[1]
            for sx, cw, dx in self.pieces(a.sprite, s):
                self.index[ky:ky + s.h, kx + dx:kx + dx + cw] = self.pic.index[s.y:s.y + s.h, s.x + sx:s.x + sx + cw]
        for a in self.tex.assets:          # the original's outline goes where our own bubble replaces it
            if a.clip:
                if a.mode == "skip" or not a.bubble or a.sprite is None:
                    raise SpecError(f"{a.id}: clip is only for a sprite whose bubble is redrawn")
                n, s = self.sprites[a.sprite], old[a.sprite]
                kx, ky = n.x + a.keep[0], n.y + a.keep[1]
                def img(q):
                    return self.pic.rgba(self.pic.sprite_palette(q), self.pic.index[q.y:q.y + q.h, q.x:q.x + q.w])
                cut = _outline(img(s), a.clip, [img(old[j]) for j in a.clip.get("same", [])])
                at = (slice(ky, ky + s.h), slice(kx, kx + s.w))
                self.index[at][cut] = self.transparent(self.pic.sprite_palette(s))
                self.changed[at] |= cut

    def target(self, a: Asset) -> tuple[int, int, int, int, int]:
        """(x, y, w, h, palette) the asset's overlay is drawn in."""
        if a.sprite is None:
            return 0, 0, self.w, len(self.index), a.palette
        s = self.sprites[a.sprite]
        return s.x, s.y, s.w, s.h, self.pic.sprite_palette(s)

    # -- colours

    def used(self, p: int, skip: np.ndarray) -> np.ndarray:
        """Indices of palette p that pixels outside `skip` may still show."""
        rects = [s for s in self.sprites if self.pic.sprite_palette(s) == p]
        use = np.zeros(256, bool)
        if rects:
            for s in rects:
                r = (slice(s.y, s.y + s.h), slice(s.x, s.x + s.w))
                use[np.unique(self.index[r][~skip[r]])] = True
        else:
            use[np.unique(self.index[~skip])] = True
        return use

    def paint(self) -> None:
        by_pal: dict[int, list] = {}
        for a in self.tex.assets:
            if a.mode == "skip":
                continue
            x, y, w, h, p = self.target(a)
            ov = layer(a, w, h)
            base = self.pic.rgba(p, self.index[y:y + h, x:x + w]).astype(np.float32) / 255
            if a.panel:
                def own(j):
                    q = self.pic.sprites[j]
                    return self.pic.rgba(self.pic.sprite_palette(q), self.pic.index[q.y:q.y + q.h, q.x:q.x + q.w])
                ov = panel_layer(a, own(a.sprite), [own(j) for j in a.panel["sprites"]], ov)
            if a.guide:
                s = self.pic.sprites[a.sprite]
                orig = self.pic.rgba(p, self.pic.index[s.y:s.y + s.h, s.x:s.x + s.w])
                ov = guide_layer(a, orig, w, h)
            if a.keys:
                ov = key_layer(a, self.pic.rgba(p, self.index[y:y + h, x:x + w]))
            ov = grime_layer(light_layer(ov, base, a.light), a.grime, a.id)
            if a.patch:
                for x0, y0, x1, y1 in a.patch:
                    base[y0:y1, x0:x1] = base[y0, x0]
            elif a.mode == "replace":
                base[:] = 0
            pb = base.copy()
            pb[..., :3] *= base[..., 3:]
            if a.bubble:                   # our bubble lies under the Japanese, the text over it
                under, over = draw_bubble(a.bubble, w, h), layer(replace(a, bubble=None), w, h)
                comp = pb + under * (1 - pb[..., 3:])
                comp = over + comp * (1 - over[..., 3:])
                changed = (over[..., 3] > 0) | ((under[..., 3] > 0) & (pb[..., 3] < 1))
            else:
                comp = ov + pb * (1 - ov[..., 3:])
                changed = ov[..., 3] > 0
            al = comp[..., 3:]
            rgb = np.where(al > 0, comp[..., :3] / np.maximum(al, 1e-6), 0)
            want = np.rint(np.clip(np.concatenate([rgb, al], 2), 0, 1) * 255).astype(np.uint8)
            ch = changed
            if a.mode == "replace":            # pixels that stay as they are keep their palette entry
                ch = (want != self.pic.rgba(p, self.index[y:y + h, x:x + w])).any(2) if a.guide or a.panel else np.ones_like(ch)
                if a.guide or a.panel:
                    ch &= (want[..., 3] > 0) | (self.pic.rgba(p, self.index[y:y + h, x:x + w])[..., 3] > 0)
                if a.patch:                    # nothing but the rectangle and the ink
                    ch = changed.copy()
                    for x0, y0, x1, y1 in a.patch:
                        ch[y0:y1, x0:x1] = True
            by_pal.setdefault(p, []).append((x, y, w, h, want, ch))
        for p, items in sorted(by_pal.items()):
            skip = np.zeros_like(self.changed)
            for x, y, w, h, _, ch in items:
                skip[y:y + h, x:x + w] |= ch
            self.changed |= skip
            n = min(self.pic.palette_size, self.pic.colours)
            pal = self.pic.palette(p).copy()
            use = self.used(p, skip)
            spare = [i for i in range(n) if not use[i]]
            live = [i for i in range(n) if use[i]]
            px = np.concatenate([it[4][it[5]] for it in items])
            if not len(px):
                continue
            cols, inv, cnt = np.unique(px, axis=0, return_inverse=True, return_counts=True)
            if spare:
                # colours the remaining palette already shows well need no slot
                dist = (((_premul(cols)[:, None] - _premul(pal[live])[None]) ** 2).sum(2).min(1)
                        if live else np.full(len(cols), 9.0))
                need = dist > 2e-4
                new = _reduce(cols[need], cnt[need] * (cols[need][:, 3] + 16.0), len(spare)) if need.any() else cols[:0]
                for slot, c in zip(spare, new):
                    pal[slot] = c
                pal = self.pic.representable(pal)          # a 16-bit CLUT stores 5551
                live = live + spare[:len(new)]
            self.clut[self.pic.clut_order(p)] = pal
            lut = np.array(live)
            near = ((_premul(cols)[:, None] - _premul(pal[lut])[None]) ** 2).sum(2)
            flat = lut[near.argmin(1)][inv.reshape(-1)]
            at = 0
            for x, y, w, h, _, ch in items:
                k = int(ch.sum())
                self.index[y:y + h, x:x + w][ch] = flat[at:at + k]
                at += k
            self.report.append(f"palette {p}: {len(spare)} spare, worst colour error "
                               f"{float(np.sqrt(near.min(1).max())):.2f}")

    def verify(self, new: tim2.Picture) -> None:
        """Exact match outside the overlays: every sprite with its palette (or the whole picture)."""
        old = self.pic
        if not old.sprites:
            for p in range(old.palettes):
                diff = (old.rgba(p) != new.rgba(p)[:old.h, :old.w]).any(2) & ~self.changed[:old.h, :old.w]
                if diff.any():
                    raise SpecError(f"{self.tex.name}: {int(diff.sum())} pixels changed outside the overlays")
            return
        for i, (s, n) in enumerate(zip(old.sprites, new.sprites)):
            p = old.sprite_palette(s)
            if p >= old.palettes:
                continue
            kx, ky = self.kept.get(i, (0, 0))
            a = old.rgba(p, old.index[s.y:s.y + s.h, s.x:s.x + s.w])
            full = (slice(n.y, n.y + n.h), slice(n.x, n.x + n.w))
            img, ours = new.rgba(p, new.index[full]), self.changed[full]
            extra = img[..., 3].astype(bool) & ~ours     # what the sprite gained must be empty
            for sx, cw, dx in self.pieces(i, s):
                r = (slice(ky, ky + s.h), slice(kx + dx, kx + dx + cw))
                diff = (a[:, sx:sx + cw] != img[r]).any(2) & ~ours[r]
                if diff.any():
                    raise SpecError(f"{self.tex.name}: sprite {i}: {int(diff.sum())} pixels changed outside the overlays")
                extra[r] = False
            if extra.any():
                raise SpecError(f"{self.tex.name}: sprite {i}: its enlarged part is not empty")

    def run(self) -> bytes:
        self.relayout()
        self.paint()
        out = self.pic.encode(self.index, self.clut, self.sprites, self.tex.fold)
        self.verify(tim2.Picture(out))
        self.flat = out                    # before a fold: the picture the gallery shows
        return tim2.fold(out) if self.tex.fold else out


def apply(raw: bytes, tex: Texture) -> bytes:
    return Editor(tim2.Picture(raw), tex).run()


# ---------------------------------------------------------------- files

def _descend(b: bytes, path: list[int], fn, level: int) -> bytes:
    """`b` with the picture at the OFS3 child path rewritten by fn; compressed layers are opened on the way."""
    k = C.kind(b)
    if k in ("gzx", "gzip"):
        m = (C.parse_gzx if k == "gzx" else C.parse_gzip)(b)
        new = _descend(m.data, path, fn, level)
        if new == m.data:
            return b
        m.data = new
        return (C.build_gzx if k == "gzx" else C.build_gzip)(m, level)
    if not path:
        return fn(b)
    a = C.Ofs3(b)
    return a.rewrite({path[0]: _descend(a.child(path[0]), path[1:], fn, level)})


def read(tex: Texture, disc: Path | None = None) -> bytes:
    got: list[bytes] = []
    _descend(((disc or config.DISC) / "cdimg" / tex.file).read_bytes(), tex.child, lambda b: got.append(b) or b, 9)
    return got[0]


# ---------------------------------------------------------------- PNG files on the ISO (PIC0, D-035)

PNG_KEYS = {"id", "file", "clear", "text", "note"}


def png_specs(lang: str) -> list[dict]:
    """The `[[png]]` tables of the spec files: an ISO PNG (`file`, e.g. PSP_GAME/PIC0.PNG), rectangles made
    transparent (`clear`), and text drawn over it."""
    out = []
    for path in sorted((ROOT / lang).glob("*.toml")):
        for p in tomllib.loads(path.read_text(encoding="utf-8")).get("png", []):
            if bad := set(p) - PNG_KEYS:
                raise SpecError(f"{path.name}: {p.get('id', '?')}: unknown png keys {sorted(bad)}")
            for t in p.get("text", []):
                if bad := set(t) - TEXT_KEYS:
                    raise SpecError(f"{path.name}: {p['id']}: unknown text keys {sorted(bad)}")
            out.append(p)
    return out


def render_png(p: dict, raw: bytes) -> bytes:
    """The ISO PNG `raw` with the spec's rectangles cleared and its text drawn over (RGBA, same size)."""
    import io
    im = Image.open(io.BytesIO(raw))
    mode = im.mode
    orig = np.asarray(im.convert("RGBA"))
    img = orig.astype(np.float32) / 255
    h, w = img.shape[:2]
    changed = np.zeros((h, w), bool)
    for x0, y0, x1, y1 in p.get("clear", []):
        img[y0:y1, x0:x1] = 0
        changed[y0:y1, x0:x1] = True
    pb = img.copy()
    pb[..., :3] *= img[..., 3:]
    for t in p.get("text", []):
        ov = draw_text(t, w, h)
        pb = ov + pb * (1 - ov[..., 3:])
        changed |= ov[..., 3] > 0
    al = pb[..., 3:]
    rgb = np.where(al > 0, pb[..., :3] / np.maximum(al, 1e-6), 0)
    new = np.rint(np.clip(np.concatenate([rgb, al], 2), 0, 1) * 255).astype(np.uint8)
    out = Image.fromarray(np.where(changed[..., None], new, orig), "RGBA")      # untouched pixels exactly as they were
    buf = io.BytesIO()
    (out if mode == "RGBA" else out.convert(mode)).save(buf, "PNG", optimize=True)
    return buf.getvalue()


def png_replacements(lang: str, read) -> dict[str, bytes]:
    """{ISO path: new PNG}. `read(path)` gives the original file from the source ISO."""
    return {p["file"]: render_png(p, read(p["file"])) for p in png_specs(lang)}


def replacements(lang: str, original, current, level: int = 9) -> dict[str, bytes]:
    """{cdimg path: new bytes}. `original(path)` reads a disc file, `current(path)` the file as built so far."""
    out: dict[str, bytes] = {}
    diary: dict[bytes, bytes] = {}                # original image -> new image, for the second copies
    for t in load(lang):
        if all(a.mode == "skip" for a in t.assets):
            continue
        pics: list[tuple[bytes, bytes]] = []           # original picture -> new picture

        def edit(raw: bytes, t=t) -> bytes:
            if not pics:
                pics.append((raw, apply(raw, t)))
            if raw != pics[0][0]:
                raise SpecError(f"{t.name}: its copies are not all the same picture")
            return pics[0][1]
        for rel in [t.file, *t.maps]:
            out[rel] = _descend(out.get(rel) or current(rel), t.child, edit, level)
        if "/diary_img/" in t.file:
            diary[hashlib.sha256(original(t.file)).digest()] = out[t.file]
    places: dict[tuple, list[Move]] = {}
    for m in load_moves(lang):
        for rel in [m.file, *m.maps]:
            places.setdefault((rel, *m.child), []).append(m)
    for (path, *child), moves in places.items():
        out[path] = _descend(out.get(path) or current(path), child, lambda raw, v=moves: move_records(raw, v), level)
    if diary:
        found: set[bytes] = set()
        for path in DIARY_ARCHIVES:
            a = C.Ofs3(current(path))
            reps = {}
            for i, e in enumerate(a.entries):
                if not e.size or C.kind(a.child(i)) != "gzip":
                    continue
                m = C.parse_gzip(a.child(i))
                key = hashlib.sha256(m.data).digest()
                if key in diary:
                    found.add(key)
                    m.data = diary[key]
                    reps[i] = C.build_gzip(m, level)
            if reps:
                out[path] = a.rewrite(reps)
        if missing := set(diary) - found:
            raise SpecError(f"{len(missing)} diary images have no second copy in {DIARY_ARCHIVES}")
    return out


# ---------------------------------------------------------------- check and gallery

def _view(img: np.ndarray, scale: int, bg=(96, 112, 128)) -> Image.Image:
    a = img[..., 3:].astype(np.float32) / 255
    im = Image.fromarray((img[..., :3] * a + np.array(bg) * (1 - a)).astype(np.uint8))
    return im.resize((im.width * scale, im.height * scale), Image.Resampling.NEAREST)


def _only(ts: list[Texture], only: str | None) -> list[Texture]:
    """The textures whose spec file stem or cdimg path contains `only` (all when None)."""
    return [t for t in ts if not only or only in t.spec.stem or only in t.name]


def check(lang: str, log=print, only: str | None = None) -> tuple[int, int]:
    """Apply every spec to the local disc import. Returns (textures, problems)."""
    n = bad = 0
    for t in _only(load(lang), only):
        n += 1
        try:
            ed = Editor(tim2.Picture(read(t)), t)
            ed.run()
            log(f"ok    {t.name}: {len(t.assets)} assets; {'; '.join(ed.report)}")
        except (SpecError, ValueError) as e:
            bad += 1
            log(f"ERROR {t.name}: {e}")
    for p in png_specs(lang):
        if only and only not in p["id"] and only not in p["file"]:
            continue
        n += 1
        try:
            render_png(p, (config.DISC / "iso" / p["file"]).read_bytes())
            log(f"ok    {p['file']}: {len(p.get('text', []))} texts")
        except (SpecError, ValueError, OSError) as e:
            bad += 1
            log(f"ERROR {p['file']}: {e}")
    return n, bad


def gallery(lang: str, out: Path | None = None, log=print, only: str | None = None) -> Path:
    """before/after crops and work/textures/<lang>/gallery.html (game pixels: local only).
    An `<id>-game.png` capture put in the same folder is shown next to them. With `only`, just those
    textures, on their own page gallery-<only>.html."""
    out = out or OUT / lang
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for t in _only(load(lang), only):
        pic = tim2.Picture(read(t))
        ed = Editor(pic, t)
        ed.run()
        new = tim2.Picture(ed.flat)
        for a in t.assets:
            if a.mode == "skip":
                rows.append(f"<tr><td><b>{html.escape(a.id)}</b><br>skip: {html.escape(a.reason)}</td></tr>")
                continue
            x, y, w, h, p = ed.target(a)
            if a.sprite is not None:
                s = pic.sprites[a.sprite]
                before = pic.rgba(p, pic.index[s.y:s.y + s.h, s.x:s.x + s.w])
            else:
                before = pic.rgba(p)
            after = new.rgba(p, new.index[y:y + h, x:x + w])
            scale = 1 if w > 300 else 2 if w > 150 else 4
            cells = []
            for tag, im in (("before", before), ("after", after)):
                name = f"{a.id}-{tag}.png"
                _view(im, scale).save(out / name)
                cells.append(f'<td><img src="{name}"><br>{tag} (x{scale})</td>')
            shot = out / f"{a.id}-game.png"
            game = f'<td><img src="{shot.name}" width="480"><br>in game</td>' if shot.is_file() else "<td></td>"
            eng = " / ".join(html.escape(x["text"]).replace("\n", " ") for x in a.texts)
            rows.append(f"<tr><td><b>{html.escape(a.id)}</b><br>{html.escape(t.name)}<br>&ldquo;{eng}&rdquo;"
                        f"<br><i>{html.escape(a.note)}</i></td>{''.join(cells)}{game}</tr>")
    import io
    for p in png_specs(lang):
        if only and only not in p["id"] and only not in p["file"]:
            continue
        raw = (config.DISC / "iso" / p["file"]).read_bytes()
        cells = []
        for tag, b in (("before", raw), ("after", render_png(p, raw))):
            _view(np.asarray(Image.open(io.BytesIO(b)).convert("RGBA")), 2).save(out / f"{p['id']}-{tag}.png")
            cells.append(f'<td><img src="{p["id"]}-{tag}.png"><br>{tag} (x2)</td>')
        eng = " / ".join(html.escape(x["text"]).replace("\n", " ") for x in p.get("text", []))
        rows.append(f"<tr><td><b>{html.escape(p['id'])}</b><br>{html.escape(p['file'])}<br>&ldquo;{eng}&rdquo;"
                    f"<br><i>{html.escape(p.get('note', ''))}</i></td>{''.join(cells)}<td></td></tr>")
    page = out / (f"gallery-{re.sub(r'[^A-Za-z0-9_-]', '_', only)}.html" if only else "gallery.html")
    page.write_text("<!doctype html><meta charset='utf-8'><title>Texture gallery (local only)</title>"
                    "<style>body{font:14px sans-serif;background:#222;color:#eee}td{padding:8px;vertical-align:top;"
                    "border-bottom:1px solid #444}img{image-rendering:pixelated;max-width:640px}</style>"
                    "<h1>Textures: before / after</h1><p>Holds game pixels: local only, never committed.</p>"
                    "<table>" + "".join(rows) + "</table>", encoding="utf-8", newline="\n")
    log(f"textures: {page}")
    return page


def walk(b: bytes, name: str):
    """(name, picture bytes) of every PIM2/TIM2 inside a file."""
    k = C.kind(b)
    if k in ("gzx", "gzip"):
        yield from walk((C.parse_gzx if k == "gzx" else C.parse_gzip)(b).data, name)
    elif k == "ofs3":
        a = C.Ofs3(b)
        for i, e in enumerate(a.entries):
            if e.size:
                yield from walk(a.child(i), f"{name}[{i}]")
    elif b[:4] in (b"PIM2", b"TIM2"):
        yield name, b


def dump(prefix: str, out: Path | None = None, log=print) -> int:
    """Decode the textures of every cdimg file under `prefix`, sprites drawn with their own palettes."""
    out = out or OUT / "dump"
    out.mkdir(parents=True, exist_ok=True)
    root = config.DISC / "cdimg"
    for f in sorted(p for p in root.rglob("*") if p.is_file() and p.relative_to(root).as_posix().startswith(prefix)):
        for name, b in walk(f.read_bytes(), f.relative_to(root).as_posix()):
            try:
                pic = tim2.Picture(b)
            except ValueError as e:
                log(f"{name}: {e}")
                continue
            img = pic.rgba(0)
            log(f"{name}: {pic.w}x{pic.h} {pic.bpp}bpp, {pic.palettes} palettes")
            for i, s in enumerate(pic.sprites):
                p = pic.sprite_palette(s)
                log(f"  sprite {i}: {s.x},{s.y} {s.w}x{s.h} palette {p}")
                if p < pic.palettes:
                    img[s.y:s.y + s.h, s.x:s.x + s.w] = pic.rgba(p, pic.index[s.y:s.y + s.h, s.x:s.x + s.w])
            _view(img, 1).save(out / (name.replace("/", "-") + ".png"))
            if pic.sprites:
                _sprite_sheet(pic).save(out / (name.replace("/", "-") + "-sprites.png"))
    return 0


def _sprite_sheet(pic: tim2.Picture, width: int = 1200) -> Image.Image:
    """Every sprite on its own, numbered with its size, scaled up when small."""
    cells, x, y, row = [], 4, 4, 0
    for i, s in enumerate(pic.sprites):
        p = pic.sprite_palette(s)
        if p >= pic.palettes or not s.w or not s.h:
            continue
        im = _view(pic.rgba(p, pic.index[s.y:s.y + s.h, s.x:s.x + s.w]), 2 if s.w <= 260 and s.h <= 130 else 1)
        w = max(im.width, 110)
        if x + w > width:
            x, y, row = 4, y + row + 18, 0
        cells.append((i, s, im, x, y))
        x, row = x + w + 10, max(row, im.height)
    out = Image.new("RGB", (width, y + row + 18), (24, 24, 24))
    d = ImageDraw.Draw(out)
    for i, s, im, cx, cy in cells:
        d.text((cx, cy), f"{i}: {s.w}x{s.h} p{pic.sprite_palette(s)}", fill=(255, 230, 0))
        out.paste(im, (cx, cy + 13))
    return out


def run(lang: str, do_gallery: bool, log=print, only: str | None = None) -> int:
    n, bad = check(lang, log, only)
    log(f"textures: {n} textures, {bad} with problems")
    if bad:
        return 1
    if do_gallery:
        gallery(lang, log=log, only=only)
    return 0
