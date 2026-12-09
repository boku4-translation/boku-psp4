from boku4.audit import MAX_BYTES, check_blob, count_added_tests


def test_rejects_japanese_text_leaking_into_repo():
    # Catches: a translation table or note committed with the original Japanese line in it.
    # Built from code points, not literal Japanese: this file must itself pass the audit.
    konnichiwa = "".join(map(chr, [0x3053, 0x3093, 0x306B, 0x3061, 0x306F]))
    data = f"ID\tSpeaker\tText\nm001:0:0\tBoku\t{konnichiwa}\n".encode("utf-8")
    findings = check_blob("translation/en/m001.tsv", data, [], [])
    assert [f.level for f in findings] == ["REJECT"]
    assert check_blob("translation/en/m001.tsv", data, [], ["translation/en/*"]) == []
    assert check_blob("README.md", "plain English — with an em dash".encode(), [], []) == []


def test_rejects_files_over_one_megabyte_even_if_allowlisted():
    # Catches: a dumped asset or build output slipping in via an allowlisted pattern.
    big = b"a" * (MAX_BYTES + 1)
    findings = check_blob("font/latin.png", big, ["font/*.png"], [])
    assert any("1 MB" in f.msg for f in findings)
    assert check_blob("font/latin.png", b"a" * MAX_BYTES, ["font/*.png"], []) == []


def test_counts_only_added_test_functions_for_the_over_three_warning():
    # Catches: test-count warning firing on removed/context lines, or missing async tests.
    diff = "+def test_a():\n+    async def test_b():\n-def test_old():\n def test_ctx():\n+def helper():\n"
    assert count_added_tests(diff) == 2


def test_disc_exemption_needs_the_exact_bytes_and_path():
    # Catches: an exemption (D-019) that also lets a changed file, or the same bytes elsewhere, skip the check.
    import hashlib

    from boku4 import audit

    data = b"font bytes"
    exempt = {("font/overlay/A.ttf", hashlib.sha256(data).hexdigest())}
    assert audit.disc_exempt("font/overlay/A.ttf", data, exempt)
    assert not audit.disc_exempt("font/overlay/A.ttf", data + b"x", exempt)
    assert not audit.disc_exempt("font/overlay/B.ttf", data, exempt)


def test_payload_match_ignores_flat_runs_but_catches_copied_content():
    # Catches: a payload audit that rejects every flat white run (the owner's hand-drawn layer, S15), or
    # one whose flat filter also waves through a real 64-byte copy of game data.
    import numpy as np

    from boku4 import audit, payload

    game = bytes(range(64)) + b"\xff\xee\xff\xff" + b"\xff" * 28     # the second block is near-flat
    index = np.unique(audit.block_fingerprints(game))
    flat = b"\x00" * 7 + b"\xff\xee\xff\xff" + b"\xff" * 60
    assert payload.content_match(flat, index) == (None, 1)
    copied = b"ours" * 5 + game[:64] + b"ours"
    assert payload.content_match(copied, index)[0] is not None


def test_short_eboot_op_copied_from_the_original_is_caught_but_number_tables_pass():
    # Catches: record ops under the 32-byte window carrying original EBOOT bytes unchecked (S15 Opus-REV
    # blind spot, D-046.5), or a gate that also rejects an op of small integers that happens to match.
    from boku4 import payload

    elf = b"\x00" * 16 + bytes(range(0x40, 0x60)) + (6).to_bytes(4, "little") + (8).to_bytes(4, "little")
    assert payload.short_op_match(bytes(range(0x44, 0x50)), [elf])  # 12 copied bytes
    assert not payload.short_op_match(elf[-8:], [elf])  # small numbers: a table
    assert not payload.short_op_match(bytes(range(0x44, 0x48)), [elf])  # one instruction
    assert not payload.short_op_match(b"ours" * 3, [elf])
