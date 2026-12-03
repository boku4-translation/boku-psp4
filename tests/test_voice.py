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
