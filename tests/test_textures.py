import struct
from pathlib import Path

import numpy as np
import pytest

from boku4 import textures, tim2


def picture(w=64, h=42, sprites=((0, 0, 32, 16), (32, 0, 32, 16))):
    """A swizzled 4 bpp PIM2 of our own with a BUV table; palette 0 is a white alpha ramp."""
    hdr = 0x30 + 8 + 12 * len(sprites)
    hdr += -hdr % 16
    rng = np.random.default_rng(4)
    index = np.zeros((h, w), np.uint8)
    for x, y, sw, sh in sprites:
        index[y:y + sh, x:x + sw] = rng.integers(0, 14, (sh, sw))     # entries 14 and 15 stay spare
    clut = np.array([[255, 255, 255, 17 * i] for i in range(16)], np.uint8)
    data = tim2.swizzle(index[:, 0::2] | index[:, 1::2] << 4)
    head = bytearray(0x10 + hdr)
    head[:8] = b"PIM2\x04\x00\x01\x00"
    struct.pack_into("<IIIHHBBBBHH", head, 0x10, hdr + len(data) + 64, 64, len(data), hdr, 16, 0, 1, 3, 4, w, h)
    head[0x40:0x48] = b"BUV\x00" + struct.pack("<I", len(sprites))
    for i, (x, y, sw, sh) in enumerate(sprites):
        struct.pack_into("<HHHHHBB", head, 0x48 + 12 * i, x, y, sw, sh, 0, 4, 3)
    return bytes(head) + data + clut.tobytes(), index


def spec(**asset):
    text = [{"text": "Ok", "at": [4, 28], "font": "Dosis", "size": 10, "weight": 800, "color": "ff2000"}]
    a = textures._asset({"id": "a", "sprite": 0, "move": [0, 24], "size": [32, 32], "text": text, **asset}, {}, Path("t"))
    return textures.Texture("t.bin", [], 64, [a], Path("t"))


def test_codec_round_trip_with_a_partial_swizzle_block():
    # Catches: a height that is no multiple of 8 (sysdata.bin[18]) decoding or re-encoding wrongly.
    raw, index = picture()
    pic = tim2.Picture(raw)
    assert (pic.index == index).all()
    assert pic.encode(pic.index) == raw


def test_overlay_keeps_every_pixel_outside_it():
    # Catches: an overlay that changes the Japanese (palette entry reuse, a bad move), and the layout faults
    # the build must refuse: ink past the rectangle, a sprite grown over its neighbour.
    raw, index = picture()
    out = textures.apply(raw, spec())
    assert out == textures.apply(raw, spec())                  # deterministic
    old, new = tim2.Picture(raw), tim2.Picture(out)
    s = new.sprites[0]
    assert (s.x, s.y, s.w, s.h, new.h) == (0, 24, 32, 32, 64)
    kept = new.rgba(0)[24:40, :32]
    assert (kept == old.rgba(0)[:16, :32]).all()               # the drawing moved, unchanged
    assert (new.rgba(0)[:16, 32:] == old.rgba(0)[:16, 32:]).all()
    ink = new.rgba(0)[40:56, :32]
    assert ((ink[..., 0] > 200) & (ink[..., 1] < 120) & (ink[..., 3] > 100)).any()
    with pytest.raises(textures.SpecError, match="leaves its"):
        textures.apply(raw, spec(size=[32, 26]))
    long = {"text": "W" * 12, "at": [4, 4], "font": "Dosis", "size": 10, "rotate": -90}     # cut off before rotating
    with pytest.raises(textures.SpecError, match="leaves its"):
        textures.draw_text(long, 16, 60)
    with pytest.raises(textures.SpecError, match="overlaps sprite 1"):
        textures.apply(raw, spec(move=[0, 0], size=[40, 32]))


def test_grown_sprites_are_packed_without_touching_the_others():
    # Catches: auto-packing that lands a grown sprite on another drawing, or a wider picture that shifts pixels.
    raw, _ = picture(sprites=((0, 0, 32, 16), (32, 0, 32, 16), (0, 16, 32, 16)))
    a = textures._asset({"id": "a", "sprite": 0, "style": "g", "beside": "Back"},
                        {"g": {"font": "Dosis", "size": 10, "weight": 800, "color": "ff2000"}}, Path("t"))
    out = textures.apply(raw, textures.Texture("t.bin", [], 64, [a], Path("t"), 128))
    old, new = tim2.Picture(raw), tim2.Picture(out)
    assert (new.w, new.h) == (128, 64) and new.sprites[0].w > 40
    for s, n in zip(old.sprites, new.sprites):
        assert (new.rgba(0)[n.y:n.y + s.h, n.x:n.x + s.w] == old.rgba(0)[s.y:s.y + s.h, s.x:s.x + s.w]).all()


def test_layout_moves_take_the_shadow_along_and_refuse_a_missing_record():
    # Catches: a moved guide that leaves its black twin behind, and a typo in a spec passing silently.
    rec = struct.pack("<hBBhh4h", 0, 1, 2, 310, 251, -1, -1, 0, 0) + struct.pack("<hBBhh4h", 0, 1, 1, 311, 252, -1, -1, 0, 0)
    sized = struct.pack("<8h", 100, 0, 212, 251, 54, 16, 1, 0)
    out = textures.move_records(rec + sized, [textures.Move("f", [0], (2, 1), (310, 251), (270, 251), None),
                                              textures.Move("f", [0], 100, (212, 251), (200, 251), (81, 16))])
    assert struct.unpack_from("<hh", out, 4) == (270, 251) and struct.unpack_from("<hh", out, 20) == (271, 252)
    assert struct.unpack_from("<4h", out, 36) == (200, 251, 81, 16)
    with pytest.raises(textures.SpecError, match="no layout record"):
        textures.move_records(rec, [textures.Move("f", [0], (2, 1), (5, 5), (6, 6), None)])


def test_guide_keeps_the_icon_and_drops_the_words():
    # Catches: an English-only guide that changes the button icon, or leaves some of the Japanese behind.
    raw, _ = picture(sprites=((0, 0, 40, 16),))
    a = textures.Asset("g", "replace", 0, 0, None, None, (0, 0), [], None, "", "r", guide={"text": "Ok", "icon": [0, 16]},
                       guide_style={"font": "Dosis", "size": 10, "weight": 800, "color": "ff2000"})
    new = tim2.Picture(textures.apply(raw, textures.Texture("t.bin", [], 64, [a], Path("t"))))
    old, s = tim2.Picture(raw).rgba(0), new.sprites[0]
    img = new.rgba(0)[s.y:s.y + s.h, s.x:s.x + s.w]
    assert (img[:, :16] == old[:16, :16]).all()
    assert not img[:, 34:, 3].any()                       # past the short English: empty
    assert (img[:, 16:34, 3] > 100).any()
