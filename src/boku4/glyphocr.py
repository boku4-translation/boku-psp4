"""Template OCR for the game font: match each atlas glyph against every JIS X 0208
character rendered with a local Japanese system font (Windows GDI).

This proposes labels and a confidence score. It never replaces review: the
glyph table is checked by vision and by decoding real strings (research/glyphs.md).
Windows-only (GDI via ctypes); no third-party dependencies.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

import numpy as np

from boku4 import font


def jis_candidates() -> list[str]:
    """Every double-byte character of cp932 rows 0x81..0x9F/0xE0..0xEA, plus printable ASCII."""
    out: list[str] = []
    seen: set[str] = set()
    for hi in list(range(0x81, 0xA0)) + list(range(0xE0, 0xEB)):
        for lo in range(0x40, 0xFD):
            if lo == 0x7F:
                continue
            try:
                ch = bytes([hi, lo]).decode("cp932")
            except UnicodeDecodeError:
                continue
            if len(ch) == 1 and ch not in seen and not ch.isspace():
                seen.add(ch)
                out.append(ch)
    for c in range(0x21, 0x7F):
        if chr(c) not in seen:
            out.append(chr(c))
    return out


def render_gdi(chars: list[str], face: str, px: int, size: int = 32) -> np.ndarray:
    """Render each char into a size x size grey bitmap (0 = paper, 255 = ink)."""
    gdi32, user32 = ctypes.WinDLL("gdi32"), ctypes.WinDLL("user32")
    H = ctypes.c_void_p
    gdi32.CreateCompatibleDC.restype = H
    gdi32.CreateCompatibleDC.argtypes = [H]
    gdi32.SelectObject.restype = H
    gdi32.SelectObject.argtypes = [H, H]
    gdi32.CreateDIBSection.argtypes = [H, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), H, wintypes.DWORD]
    gdi32.CreateFontW.argtypes = [ctypes.c_int] * 5 + [wintypes.DWORD] * 8 + [wintypes.LPCWSTR]
    gdi32.SetBkColor.argtypes = [H, wintypes.DWORD]
    gdi32.SetTextColor.argtypes = [H, wintypes.DWORD]
    gdi32.TextOutW.argtypes = [H, ctypes.c_int, ctypes.c_int, wintypes.LPCWSTR, ctypes.c_int]
    gdi32.GetStockObject.restype = H
    gdi32.DeleteObject.argtypes = [H]
    gdi32.DeleteDC.argtypes = [H]
    user32.FillRect.argtypes = [H, ctypes.c_void_p, H]
    hdc = gdi32.CreateCompatibleDC(None)

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                    ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                    ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

    bih = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), size, -size, 1, 32, 0, 0, 0, 0, 0, 0)
    bits = ctypes.c_void_p()
    gdi32.CreateDIBSection.restype = H
    bmp = gdi32.CreateDIBSection(hdc, ctypes.byref(bih), 0, ctypes.byref(bits), None, 0)
    gdi32.SelectObject(hdc, bmp)
    gdi32.CreateFontW.restype = H
    ANTIALIASED_QUALITY, SHIFTJIS_CHARSET = 4, 128
    hfont = gdi32.CreateFontW(-px, 0, 0, 0, 400, 0, 0, 0, SHIFTJIS_CHARSET, 0, 0, ANTIALIASED_QUALITY, 0, face)
    gdi32.SelectObject(hdc, hfont)
    gdi32.SetBkColor(hdc, 0x000000)
    gdi32.SetTextColor(hdc, 0xFFFFFF)
    rect = wintypes.RECT(0, 0, size, size)
    out = np.zeros((len(chars), size, size), np.uint8)
    buf = (ctypes.c_ubyte * (size * size * 4)).from_address(bits.value)
    for i, ch in enumerate(chars):
        user32.FillRect(hdc, ctypes.byref(rect), gdi32.GetStockObject(4))  # BLACK_BRUSH
        gdi32.TextOutW(hdc, 4, 4, ch, 1)
        gdi32.GdiFlush()
        a = np.frombuffer(bytes(buf), np.uint8).reshape(size, size, 4)
        out[i] = a[:, :, 1]
    gdi32.DeleteObject(hfont)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(hdc)
    return out


def _normalize(imgs: np.ndarray, box: int = 20) -> np.ndarray:
    """Crop each image to its ink bounding box, scale it into box x box (keeping aspect
    ratio, centered), blur slightly and return unit vectors. Empty images -> zero vectors."""
    n = imgs.shape[0]
    out = np.zeros((n, box, box), np.float32)
    for i in range(n):
        im = imgs[i].astype(np.float32)
        ys, xs = np.nonzero(im > im.max() * 0.25) if im.max() > 0 else ((), ())
        if len(ys) == 0:
            continue
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        crop = im[y0:y1, x0:x1]
        h, w = crop.shape
        s = (box - 2) / max(h, w)
        nh, nw = max(1, round(h * s)), max(1, round(w * s))
        yy = np.minimum((np.arange(nh) / s).astype(int), h - 1)
        xx = np.minimum((np.arange(nw) / s).astype(int), w - 1)
        sc = crop[yy][:, xx]
        oy, ox = (box - nh) // 2, (box - nw) // 2
        out[i, oy:oy + nh, ox:ox + nw] = sc
    k = np.array([1, 2, 1], np.float32) / 4
    out = np.apply_along_axis(lambda v: np.convolve(v, k, "same"), 1, out)
    out = np.apply_along_axis(lambda v: np.convolve(v, k, "same"), 2, out)
    flat = out.reshape(n, -1)
    flat -= flat.mean(1, keepdims=True)
    norm = np.linalg.norm(flat, axis=1, keepdims=True)
    norm[norm == 0] = 1
    return flat / norm


def _bbox_aspect(imgs: np.ndarray) -> np.ndarray:
    """(height, width) of the ink box relative to the cell, for size-sensitive pairs (small vs full kana)."""
    out = np.zeros((imgs.shape[0], 2), np.float32)
    for i, im in enumerate(imgs):
        ys, xs = np.nonzero(im > (im.max() * 0.25 if im.max() else 1))
        if len(ys):
            out[i] = (ys.max() - ys.min() + 1, xs.max() - xs.min() + 1)
    return out


def _rarity(ch: str) -> float:
    """Prior penalty: JIS level-2 kanji and odd symbols are rare in a children's game."""
    try:
        b = ch.encode("cp932")
    except UnicodeEncodeError:
        return 0.1
    if len(b) == 2 and b[0] >= 0x98 and (b[0] > 0x98 or b[1] >= 0x9F):
        return 0.06            # JIS X 0208 level 2 (0x989F and up)
    if len(b) == 2 and 0x83 <= b[0] <= 0x84 and not (0x8340 <= int.from_bytes(b, "big") <= 0x8396):
        return 0.03            # Greek, Cyrillic, box drawing
    return 0.0


def propose(at: np.ndarray, faces=(("MS Gothic", 16), ("Yu Gothic", 16)), top: int = 3):
    """Yield (index, [(char, score), ...]) for every non-blank glyph."""
    chars = jis_candidates()
    prior = np.array([_rarity(c) for c in chars], np.float32)
    idx = [i for i in range(font.count(at)) if not font.is_blank(at, i)]
    glyphs = np.stack([font.glyph(at, i) for i in idx]).astype(np.float32) * 17
    g_vec = _normalize(glyphs)
    g_box = _bbox_aspect(glyphs) / font.CELL
    best = np.full((len(idx), len(chars)), -1.0, np.float32)
    for face, px in faces:
        r = render_gdi(chars, face, px)
        c_vec = _normalize(r)
        c_box = _bbox_aspect(r) / px
        sim = g_vec @ c_vec.T
        # penalize ink-box size mismatch (small kana, punctuation)
        dh = np.abs(g_box[:, None, 0] - c_box[None, :, 0])
        dw = np.abs(g_box[:, None, 1] - c_box[None, :, 1])
        sim = sim - 0.5 * (dh + dw)
        best = np.maximum(best, sim - prior[None, :])
    order = np.argsort(-best, axis=1)[:, :top]
    for row, i in enumerate(idx):
        yield i, [(chars[j], float(best[row, j])) for j in order[row]]
