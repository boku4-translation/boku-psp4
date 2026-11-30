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
