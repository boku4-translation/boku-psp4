"""State-set manifest and sweep day parsing (no emulator needed)."""

import os

import pytest

from boku4 import states, sweep


def _iso(tmp_path, body=b"x" * 5000, name="a.iso"):
    p = tmp_path / name
    p.write_bytes(body)
    return p


def test_states_refused_when_iso_rebuilt(tmp_path, monkeypatch):
    # Catches: day states made from one ISO being loaded on a rebuilt/different ISO (S09 crash).
    monkeypatch.setattr(states, "STATES", tmp_path / "states")
    iso = _iso(tmp_path)
    assert "missing" in states.stale_reason(iso)            # no manifest yet
    states.write_manifest(iso)
    assert states.require_matching(iso) == tmp_path / "states" / "a"
    st = iso.stat()
    iso.write_bytes(b"y" * 5000)                             # same size, new content
    os.utime(iso, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
    with pytest.raises(states.StaleStates, match="boku4 states .*--base"):
        states.require_matching(iso)
    iso.write_bytes(b"y" * 4000)                             # size change
    assert "size" in states.stale_reason(iso)


def test_same_content_new_mtime_still_matches(tmp_path, monkeypatch):
    # Catches: a rebuild to identical bytes (touched file) wrongly invalidating the states.
    monkeypatch.setattr(states, "STATES", tmp_path / "states")
    iso = _iso(tmp_path)
    states.write_manifest(iso)
    st = iso.stat()
    os.utime(iso, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
    assert states.stale_reason(iso) is None


def test_parse_days():
    # Catches: --days ranges/lists mis-parsed or out-of-range days accepted.
    assert sweep.parse_days("3,5,9-11") == [3, 5, 9, 10, 11]
    assert sweep.parse_days(None) == list(range(1, 32))
    with pytest.raises(ValueError):
        sweep.parse_days("30-32")


def test_key_mappings_join_the_existing_section_when_controls_ini_has_a_bom(tmp_path):
    # Catches: a BOM before [ControlMapping] (PPSSPP writes one) making ensure_state_keys add a second
    # section, which PPSSPP then reads instead of the real one (S11: every button but the arrows unmapped).
    from boku4 import ppsspp
    c = tmp_path / "controls.ini"
    c.write_text(chr(0xFEFF) + "[ControlMapping]\nCircle = 1-52\n", encoding="utf-8")
    ppsspp.ensure_state_keys(c, {"Screenshot": "1-140"})
    lines = c.read_text(encoding="utf-8-sig").splitlines()
    assert lines.count("[ControlMapping]") == 1 and "Circle = 1-52" in lines and "Screenshot = 1-140" in lines


def test_wait_until_gives_up_at_its_timeout_and_runs_between_on_each_miss():
    # Catches: a harness wait that never ends (no timeout) or that skips the tap between polls,
    # which would leave the new-game path stuck on the title screen.
    from boku4 import ppsspp

    taps = []
    assert ppsspp.wait_until(lambda: None, 0.2, 0.05, lambda: taps.append(1)) is None
    assert 2 <= len(taps) <= 6
    n = iter([0, 0, 7])
    assert ppsspp.wait_until(lambda: next(n), 1.0, 0.01) == 7
