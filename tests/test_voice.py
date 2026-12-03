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
