import struct
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from boku4 import textures, tim2


def picture(w=64, h=42, sprites=((0, 0, 32, 16), (32, 0, 32, 16)), tag=b"BUV"):
    """A swizzled 4 bpp PIM2 of our own with a BUV table (or BUW: 2 more bytes per sprite);
    palette 0 is a white alpha ramp."""
    k = tim2.SPRITE_TABLES[tag + bytes(1)]
    hdr = 0x30 + 8 + k * len(sprites)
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
    head[0x40:0x48] = tag + bytes(1) + struct.pack("<I", len(sprites))
    for i, (x, y, sw, sh) in enumerate(sprites):
        struct.pack_into("<HHHHHBB", head, 0x48 + k * i, x, y, sw, sh, 0, 4, 3)
        head[0x48 + k * i + 12:0x48 + k * (i + 1)] = bytes([0, 0xFF])[:k - 12]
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


def test_a_buw_sprite_table_is_read_and_written_at_its_own_stride():
    # Catches: the BUW table of the map atlases and fish dish cards (14-byte records) read as BUV (12), which
    # gives the sprites wrong rectangles and palettes, or a re-encode that overwrites the 2 extra bytes.
    raw, _ = picture(tag=b"BUW")
    pic = tim2.Picture(raw)
    assert [(s.x, s.w, s.psm) for s in pic.sprites] == [(0, 32, 4), (32, 32, 4)]
    moved = [tim2.Sprite(0, 8, 32, 16, 0, 4, 3), pic.sprites[1]]
    out = tim2.Picture(pic.encode(pic.index, sprites=moved))
    assert out.sprites == moved and out.raw[0x48 + 12:0x48 + 14] == bytes([0, 0xFF])


def test_a_16_bit_clut_round_trips_and_stores_new_colours_as_5551():
    # Catches: the 3D sea textures' 16-bit CLUTs (type 0x01/0x81) decoded with the wrong bit order or alpha, a
    # re-encode that is not byte-identical, or an overlay colour that changes when the CLUT packs it to 5551.
    raw, index = picture()
    hdr = struct.unpack_from("<H", raw, 0x1C)[0]
    ramp = np.array([i | (31 - i) << 5 | (i * 2 % 32) << 10 | (i >= 8) << 15 for i in range(16)], "<u2")
    head = bytearray(raw[:0x10 + hdr])
    head[0x10 + 0x12] = 0x81
    struct.pack_into("<II", head, 0x10, struct.unpack_from("<I", raw, 0x10)[0] - 32, 32)
    raw16 = bytes(head) + raw[0x10 + hdr:-64] + ramp.tobytes()
    pic = tim2.Picture(raw16)
    assert pic.clut[3].tolist() == [3 << 3 | 3 >> 2, 28 << 3 | 28 >> 2, 6 << 3 | 6 >> 2, 0]
    assert pic.clut[9, 3] == 255 and pic.encode(pic.index) == raw16
    ed = textures.Editor(pic, spec())
    ed.run()
    new = tim2.Picture(ed.flat)
    assert (new.clut == pic.representable(new.clut)).all()
    assert (new.rgba(0, ed.index) == tim2.Picture(new.encode(ed.index)).rgba(0, ed.index)).all()


def test_grime_and_light_touch_only_the_overlay_and_repeat_exactly():
    # Catches: aging noise that changes between builds (unseeded) or leaks outside the English, and a light map
    # that brightens a premultiplied pixel past its own alpha.
    ov = np.zeros((16, 16, 4), np.float32)
    ov[4:12, 4:12] = [0.9, 0.9, 0.9, 1.0]
    a, b = textures.grime_layer(ov, 0.7, "x"), textures.grime_layer(ov, 0.7, "x")
    assert (a == b).all() and (a[ov[..., 3] == 0] == 0).all() and a[4:12, 4:12, 0].min() < 0.9
    base = np.ones((16, 16, 4), np.float32)
    base[:, :8, :3] = 0.2
    lit = textures.light_layer(ov, base, 1.0)
    assert lit[8, 5, 0] < lit[8, 10, 0] and (lit[..., :3] <= lit[..., 3:] + 1e-6).all()


def test_an_iso_png_keeps_its_size_mode_and_pixels_outside_the_cleared_box():
    # Catches: PIC0 (D-035.1) rewritten at another size or colour mode (the XMB would reject it), or the kept
    # logo touched by the blurb's clearing.
    import io
    src = Image.fromarray(np.random.default_rng(1).integers(0, 256, (40, 60, 4), np.uint8), "RGBA")
    buf = io.BytesIO()
    src.save(buf, "PNG")
    out = Image.open(io.BytesIO(textures.render_png({"clear": [[0, 0, 60, 20]], "text": [
        {"text": "Hi", "at": [30, 14], "font": "Dosis", "size": 10, "color": "ffffff", "align": "center"}]},
        buf.getvalue())))
    a = np.asarray(out)
    assert out.size == (60, 40) and out.mode == "RGBA"
    assert (a[22:] == np.asarray(src)[22:]).all() and a[0, 0, 3] == 0 and a[5:16, 20:40, 3].max() > 0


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


def test_a_bubble_label_drops_the_japanese_and_keeps_its_own_breaks():
    # Catches: Japanese left behind in an English-only bubble, words past the box, a forced line break ignored.
    raw, _ = picture(sprites=((0, 0, 64, 40),), h=48)
    style = {"font": "Dosis", "size": 13, "weight": 700, "color": "ff2000"}
    a = textures.Asset("l", "replace", 0, 0, None, None, (0, 0), [], None, "", "r",
                       label={"text": "Bug Cage", "box": [8, 4, 56, 36]}, label_style=style)
    img = tim2.Picture(textures.apply(raw, textures.Texture("t.bin", [], None, [a], Path("t")))).rgba(0)[:40, :64]
    ink = img[..., 3] > 0
    assert ink.any() and not ink[:2].any() and not ink[38:].any() and not ink[:, :7].any() and not ink[:, 57:].any()
    two = textures.label_text(textures.replace(a, label={"text": "A\nB C"}), 64, 40)
    assert two["text"] == "A\nB C"
    with pytest.raises(textures.SpecError, match="does not fit"):
        textures.label_text(textures.replace(a, label={"text": "Incomprehensibilities"}), 30, 40)


def test_a_tinted_layer_takes_the_variants_light(tmp_path):
    # Catches: a hand-drawn layer drawn at full brightness in a night variant (tint ignored), or the tint
    # changing its transparency.
    png = tmp_path / "l.png"
    Image.fromarray(np.full((4, 4, 4), [200, 200, 200, 255], np.uint8)).save(png)
    a = textures.Asset("l", "overlay", 0, 0, None, None, (0, 0), [], png, "", "", tint=(0.5, 0.25, 1.0))
    out = textures.layer(a, 4, 4)
    assert np.allclose(out[0, 0], [100 / 255, 50 / 255, 200 / 255, 1], atol=1e-3)


def test_a_patch_repaints_its_rectangle_only():
    # Catches: a one-sign replacement that clears or recolours the rest of its sprite.
    raw, _ = picture(sprites=((0, 0, 64, 40),), h=48)
    text = [{"text": "I", "at": [16, 20], "font": "Dosis", "size": 10, "color": "ff2000", "align": "center"}]
    a = textures.Asset("p", "replace", 0, 0, None, None, (0, 0), text, None, "", "r", patch=((8, 8, 24, 24),))
    new = tim2.Picture(textures.apply(raw, textures.Texture("t.bin", [], None, [a], Path("t")))).rgba(0)
    old, rest = tim2.Picture(raw).rgba(0), np.ones((40, 64), bool)
    rest[8:24, 8:24] = False
    assert (new[:40, :64][rest] == old[:40, :64][rest]).all()
    assert (new[9, 9] == old[8, 8]).all() and (new[8:24, 8:24] != old[8, 8]).any()


def test_layout_moves_take_the_shadow_along_and_refuse_a_missing_record():
    # Catches: a moved guide that leaves its black twin behind, and a typo in a spec passing silently.
    rec = struct.pack("<hBBhh4h", 0, 1, 2, 310, 251, -1, -1, 0, 0) + struct.pack("<hBBhh4h", 0, 1, 1, 311, 252, -1, -1, 0, 0)
    sized = struct.pack("<8h", 100, 0, 212, 251, 54, 16, 1, 0)
    out = textures.move_records(rec + sized, [textures.Move("f", [0], (2, 1), (310, 251), (270, 251), None),
                                              textures.Move("f", [0], 100, (212, 251), (200, 251), (81, 16))])
    assert struct.unpack_from("<hh", out, 4) == (270, 251) and struct.unpack_from("<hh", out, 20) == (271, 252)
    assert struct.unpack_from("<4h", out, 36) == (200, 251, 81, 16)
    # the sumo screens' own record forms (a "prepare" record must not match as a window record, nor the reverse)
    prep = struct.pack("<4B4h", 11, 1, 2, 99, -52, -99, -1, -1) + bytes(4)
    out = textures.move_records(prep, [textures.Move("f", [0], (1, 2), (-52, -99), (-72, -115), None, "prepare")])
    assert struct.unpack_from("<hh", out, 4) == (-72, -115)
    er = struct.pack("<ii4h", 11, 10, 2, 5, 218, 20)
    out = textures.move_records(er, [textures.Move("f", [0], (2, 5), (218, 20), (186, 20), None, "eraser")])
    assert struct.unpack_from("<4h", out, 8) == (2, 5, 186, 20)
    with pytest.raises(textures.SpecError, match="no layout record"):
        textures.move_records(rec, [textures.Move("f", [0], (2, 1), (5, 5), (6, 6), None)])
    # a layout (or picture) repeated in maps that no text surface names: missing copies would stay Japanese
    assert textures._copies({"file": "map_gz/M_A.bin.gz", "maps": ["B"]}) == ["map_gz/M_B.bin.gz"]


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


def test_strips_stack_the_english_and_cells_move_whole():
    # Catches: a strip whose long name shrinks past reading or pushes the Japanese, numeral cells cut by their step,
    # and a folded picture (two 4 bpp layers in one 8 bpp one) that mixes the layers or cuts a sprite at the fold.
    style = {"font": "Knewave", "size": 15, "stretch": 1.15, "color": "ffffff", "spacing": 1.2}
    raw, _ = picture(w=128, h=48, sprites=((0, 0, 32, 48), (32, 0, 64, 16)))
    strip = textures.Asset("s", "overlay", 0, 0, None, None, (0, 0), [], None, "", "",
                           strip="GIANT SPIN CRADLE", strip_style=style)
    cells = textures.Asset("c", "overlay", 1, 0, None, None, (0, 0), [], None, "", "",
                           cells={"texts": ["1", "2"], "step": 54, "at": [43, 12]}, cell_style={**style, "size": 10})
    ed = textures.Editor(tim2.Picture(raw), textures.Texture("t", [], 1024, [strip, cells], Path("t"), 512, fold=True))
    folded, old, flat = tim2.Picture(ed.run()), tim2.Picture(raw), tim2.Picture(ed.flat)
    s, c = flat.sprites
    assert s.w == 32 + textures.STRIP_W and 100 < s.h <= textures.STRIP_H        # grown, not shrunk to 48 px
    img = flat.rgba(0)
    assert (img[s.y:s.y + 48, s.x:s.x + 32] == old.rgba(0)[:48, :32]).all()
    for k in (0, 1):
        assert (img[c.y:c.y + 16, c.x + 54 * k:c.x + 54 * k + 32] == old.rgba(0)[:16, 32 + 32 * k:64 + 32 * k]).all()
    assert (folded.w, folded.h, folded.bpp) == (512, 512, 8)
    # a sprite of the lower half decodes the same through the high nibble
    low = tim2.Sprite(0, 600, 32, 16, 0, 4, 3)
    tall = flat.index.copy()
    tall[600:616, :32] = np.arange(512).reshape(16, 32) % 16
    q = tim2.Picture(tim2.fold(flat.encode(tall, flat.clut, [s, low], tall=True)))
    t = q.sprites[1]
    assert (t.y, t.csa) == (88, 16)
    assert (q.rgba(q.sprite_palette(t), q.index[88:104, :32]) == flat.rgba(0, tall[600:616, :32])).all()
    with pytest.raises(ValueError, match="across the fold"):
        tim2.fold(flat.encode(tall, flat.clut, [s, tim2.Sprite(0, 500, 32, 16 * 2, 0, 4, 3)], tall=True))


def test_panel_background_drops_the_lettering_and_its_shadow():
    # Catches: a rebuilt panel background that keeps specks of the old labels, or changes clean pixels.
    rng = np.random.default_rng(7)
    bg = np.zeros((20, 30, 4), np.uint8)
    bg[..., 0], bg[..., 3] = rng.integers(120, 126, (20, 30)), 255
    panels = []
    for k in range(6):
        p = bg.copy()
        p[2 + 3 * k:4 + 3 * k, 3:27, :3] = 40, 0, 0            # shadow
        p[1 + 3 * k:3 + 3 * k, 2:26, :3] = 255                 # lettering
        panels.append(p)
    out = textures.panel_background(panels).astype(int)
    assert np.abs(out - bg).max() <= 10
