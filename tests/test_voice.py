from pathlib import Path

import pytest

from boku4 import config, voice


def _vgmstream() -> Path:
    try:
        return config.path("tools", "vgmstream")
    except config.ConfigError as e:
        pytest.skip(f"vgmstream not configured: {e}")


def test_unnamed_streams_decode_with_bank_index_names(tmp_path):
    # Catches: a bank whose streams have no names (the SE banks) made vgmstream's ?n
    # expand to the whole input path, so nothing was written and the decode aborted.
    bank = voice.SOUND / "se" / "keshisumo_all.sgd"
    if not bank.is_file():
        pytest.skip("disc/ not imported")
    clips = voice._decode_bank(_vgmstream(), bank, tmp_path)
    assert len(clips) == 13
    assert [c.name for c in clips[:2]] == ["keshisumo_all_01", "keshisumo_all_02"]
    assert all(c.seconds > 0 for c in clips)


def test_pmf_audio_keeps_bare_frames_across_packet_splits():
    # Catches: the movies' ATRAC3+ track losing frame sync when a frame is split over two
    # private-stream packets, or the 8-byte frame headers leaking into the OMA data.
    params, size = 0x285C, 744
    frames = [bytes([n]) * size for n in range(3)]
    stream = b"".join(b"\x0f\xd0" + params.to_bytes(2, "big") + bytes(4) + f for f in frames)

    def packet(sub: int, data: bytes, hl: int) -> bytes:
        body = bytes([0x81, 0x80, hl]) + bytes(hl) + bytes([sub, 0, 0, 0]) + data
        return b"\x00\x00\x01\xbd" + len(body).to_bytes(2, "big") + body

    cut = 1000  # inside the second frame
    pmf = bytes(0x800) + packet(0, stream[:cut], 8) + packet(1, b"other", 5) + packet(0, stream[cut:], 5)
    oma = voice.pmf_audio(pmf)
    assert oma[:3] == b"ea3" and oma[10:13] == b"EA3"
    assert int.from_bytes(oma[10 + 33:10 + 36], "big") == params
    assert oma[10 + 96:] == b"".join(frames)


def test_subtitle_rle_matches_the_asm_decoder():
    # Catches: a pixel stream the overlay (asm/subs.asm) decodes wrongly: clear runs over 128 px,
    # ink runs over 8 px, runs that cross a row end, a last run cut short.
    import numpy as np
    from boku4 import subtitles

    w, h = 150, 3
    alpha = np.zeros((h, w), np.float32)
    alpha[0, 140:150] = 1.0          # an ink run that crosses into row 1
    alpha[1, 0:12] = 1.0
    alpha[2, 5] = 1 / 3
    fill = np.ones((h, w), np.float32)
    fill[1, 3] = 0.0
    want = np.where(np.rint(alpha * 3) > 0, np.rint(alpha * 3) * 4 + np.rint(fill * 3), 0).astype(int)
    got, data = [], subtitles.rle(alpha, fill)
    for b in data:                   # the asm's reading of each byte
        run, px = ((b >> 4 & 7) + 1, b & 15) if b & 0x80 else (b + 1, 0)
        got += [px] * run
    assert got == want.ravel().tolist()


def test_vox_clip_length_and_key_follow_the_name_index():
    # Catches: a VOX line keyed or timed from the wrong wave (the NAME entry's index, not its position,
    # picks the WAVE entry), or a non-clip name like "!dummy" getting a key the asm would never build.
    import struct

    from boku4 import subtitles

    names = [(0x30000001, b"003541_04"), (0x30000000, b"003541_00"), (0x3000000F, b"!dummy")]
    strings = b"".join(n + b"\0" for _, n in names)
    name_chunk = b"NAME" + struct.pack("<III", 0, 0, len(names))
    offs, pos = [], len(name_chunk) + 8 * len(names)
    for _, n in names:
        offs.append(pos)
        pos += len(n) + 1
    name_chunk += b"".join(struct.pack("<II", k, o) for (k, _), o in zip(names, offs)) + strings
    waves = [struct.pack("<14I", 0, 0, 0, 44100, 0, 0, 0, 0, s, 0, 0, 0, 0, 0) for s in (44100, 22050)]
    data = name_chunk + b"WAVE" + struct.pack("<III", 0, 0, len(waves)) + b"".join(waves)
    got = subtitles.bank_clips(data)
    assert got == {"003541_00": 1.0, "003541_04": 0.5}      # index 0x10 of "!dummy" is past the waves
    assert subtitles.clip_key("003541_04") == 354104
    assert subtitles.clip_key("!dummy") is None


def test_movie_sheets_play_the_movie_the_overlay_draws():
    # Catches: movie-sheets setting a movie index whose cues the overlay (subtitles.TABLE) keys to another movie.
    from boku4 import moviesheet, subtitles

    for name, idx in moviesheet.MOVIES.items():
        assert subtitles.TABLE[idx] == name
    assert set(moviesheet.MOVIES) == set(subtitles.TABLE)


def test_credit_lines_stack_at_the_bottom_and_lift_only_the_speech_they_overlap():
    # Catches (D-041.2): a speech cue drawn over a credit caption, two credits of one card drawn on top of
    # each other or in reverse reading order, or speech lifted while no credit is on screen; (D-041.4) a
    # caption jumping to another line while it is up, or a fifth line at once passing lint.
    import pytest
    from boku4.subtitles import CREDIT_BOTTOM, CREDIT_GAP, SCREEN_H, BOTTOM, TOP, Cue, credit_slots, placements

    items = [(Cue("a", 0, 5, "credit"), 100, 10), (Cue("b", 0, 5, "credit"), 100, 10),
             (Cue("c", 2, 4, "speech"), 300, 30), (Cue("d", 6, 8, "speech"), 300, 30),
             (Cue("e", 1, 3, "lyric"), 200, 20)]
    a, b, c, d, e = placements(items)
    assert b == SCREEN_H - CREDIT_BOTTOM - 10 and a == b - CREDIT_GAP - 10     # the first row on top
    assert c == a - CREDIT_GAP - 30 and d == SCREEN_H - BOTTOM - 30 and e == TOP
    roll = [Cue(f"r{k}", k, k + 3.5, "credit") for k in range(4)] + [Cue("r4", 3.5, 7, "credit")]
    assert credit_slots(roll) == {0: 0, 1: 1, 2: 2, 3: 3, 4: 0}       # r4 takes the line r0 left, r1-r3 stay put
    with pytest.raises(ValueError, match="more than 4"):
        credit_slots(roll[:4] + [Cue("r4", 3.4, 7, "credit")])


def test_credit_lines_share_a_baseline_with_or_without_descenders():
    # Catches (D-046.4): credit captions cropped to their own ink, so a line with "g" or "y" sits higher
    # than one without when both are stacked from the bottom edge.
    from boku4 import latinfont, translation
    from boku4.subtitles import render

    if not (config.BUILD / "font" / "widths.bin").is_file():
        pytest.skip("needs build/font/widths.bin from `boku4 font` (reads the disc)")
    layout, glyphs = translation.Layout.load("en"), latinfont.load_glyphs()
    plain, low = (render(t, layout, glyphs, credit=True)[0] for t in ("Art: Kazuo", "Sound: Noburo Masuda gy"))
    assert plain.shape[0] == low.shape[0]
    assert render("Art: Kazuo", layout, glyphs)[0].shape[0] < plain.shape[0]     # speech still crops to ink
