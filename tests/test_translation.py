from dataclasses import replace
from boku4 import translation, vwf


def test_row_covers_its_whole_japanese_group_and_overrides_stay_local(tmp_path, monkeypatch):
    # Catches: a translated row reaching only its own id (identical Japanese lines elsewhere stay
    # untranslated), a per-id override leaking into the rest of its group, or an `{empty}` override
    # dropped as untranslated or drawn as literal characters (S08 fishing menu pieces).
    monkeypatch.setattr(translation, "ROOT", tmp_path)
    (tmp_path / "en").mkdir()
    (tmp_path / "en" / "day01.tsv").write_text(
        "id\tspeaker\ttext\nA:000:00\tMom\tHi\n# NOTE a note\nB:000:00\t\tYo\nA:000:02\t\tHo\n"
        "A:000:03\t\t{empty}\n",
        encoding="utf-8")
    ja = translation.Japanese(text={}, voice={}, group={"A:000:00": "g1", "A:000:01": "g1",
                                                        "A:000:02": "g1", "A:000:03": "g1", "B:000:00": "g2"},
                              members={"g1": ["A:000:00", "A:000:01", "A:000:02", "A:000:03"],
                                       "g2": ["B:000:00"]},
                              order=["A:000:00", "B:000:00"], day={})
    chars = "HiMomYo: "
    cm = {ch: 0x100 + k for k, ch in enumerate(chars)}
    table = bytearray(2048)
    for ch, c in cm.items():
        table[c] = 0x80 | 4 if ch == " " else 8
    layout = translation.Layout(cm, vwf.Widths(bytes(table)),
                                vwf.Box(x=0, y=0, line_pitch=18, max_width=400, lines_per_page=3,
                                        fixed_advance=18), "{speaker}: {text}")
    out = translation.texts_for_build("en", ja, layout, log=lambda *_: None)
    enc = lambda s: vwf.notation([cm[ch] for ch in s])
    assert out == {"A:000:00": enc("Mom: Hi"), "A:000:01": enc("Mom: Hi"), "A:000:02": enc("Ho"),
                   "A:000:03": enc(""), "B:000:00": enc("Yo")}
    assert translation.load("en")[0].comments == [("NOTE", "a note")]


def test_lint_fits_a_group_row_only_to_members_without_their_own_row(tmp_path, monkeypatch):
    # Catches: lint measuring a group's row against a member that has its own override (S08: the fishing
    # menu's "(last 24 hours)" failed against TRAD:001:003, whose override is a lone bracket).
    from boku4 import lint

    monkeypatch.setattr(translation, "ROOT", tmp_path)
    (tmp_path / "en").mkdir()
    rows = "id\tspeaker\ttext\nFISH:034:005\t\taaa bbb ccc\n"
    (tmp_path / "en" / "sys-x.tsv").write_text(rows + "TRAD:001:003\t\taa\n", encoding="utf-8")
    (tmp_path / "en" / "status.tsv").write_text(
        "id\tstatus\nFISH:034:005\tdrafted\nTRAD:001:003\tdrafted\n", encoding="utf-8")
    ja = translation.Japanese(text={"FISH:034:005": "x", "TRAD:001:003": "x"}, voice={},
                              group={"FISH:034:005": "g", "TRAD:001:003": "g"},
                              members={"g": ["FISH:034:005", "TRAD:001:003"]}, order=[], day={})
    cm = {ch: 0x100 + k for k, ch in enumerate("abc ")}
    table = bytearray(2048)
    for ch, c in cm.items():
        table[c] = 0x80 | 4 if ch == " " else 10
    layout = translation.Layout(cm, vwf.Widths(bytes(table)),
                                vwf.Box(x=0, y=0, line_pitch=18, max_width=400, lines_per_page=3,
                                        fixed_advance=18), "{speaker}: {text}",
                                {"FISH": {"max_px": 400}, "TRAD": {"max_px": 50}})
    rep = lint.Report()
    lint.check_rows("en", ja, layout, rep)
    assert rep.errors == []
    (tmp_path / "en" / "sys-x.tsv").write_text(rows, encoding="utf-8")   # no override: TRAD gets the long text
    (tmp_path / "en" / "status.tsv").write_text("id\tstatus\nFISH:034:005\tdrafted\n", encoding="utf-8")
    rep = lint.Report()
    lint.check_rows("en", ja, layout, rep)
    assert any("TRAD:001:003" in e and "max_px" in e for e in rep.errors)


def test_lint_flags_a_dropped_effect_unless_the_row_explains_it(tmp_path, monkeypatch):
    # Catches: an English line that loses a Japanese number field / colour tag passing lint silently,
    # or a row with a `# EFFECT` note still failing.
    from boku4 import lint

    monkeypatch.setattr(translation, "ROOT", tmp_path)
    (tmp_path / "en").mkdir()
    (tmp_path / "en" / "day01.tsv").write_text(
        "id\tspeaker\ttext\nA:000:00\t\tLeft: N\nB:000:00\t\tLeft\n# EFFECT shown on the HUD instead\n",
        encoding="utf-8")
    (tmp_path / "en" / "status.tsv").write_text("id\tstatus\nA:000:00\tdrafted\nB:000:00\tdrafted\n",
                                                encoding="utf-8")
    ja = translation.Japanese(text={"A:000:00": "{G:117}{num:8007}", "B:000:00": "{G:118}{num:8007}"},
                              voice={}, group={"A:000:00": "g1", "B:000:00": "g2"},
                              members={"g1": ["A:000:00"], "g2": ["B:000:00"]}, order=[], day={})
    cm = {ch: 0x100 + k for k, ch in enumerate("Left: N")}
    table = bytearray(2048)
    for ch, c in cm.items():
        table[c] = 0x80 | 4 if ch == " " else 8
    layout = translation.Layout(cm, vwf.Widths(bytes(table)),
                                vwf.Box(x=0, y=0, line_pitch=18, max_width=400, lines_per_page=3,
                                        fixed_advance=18), "{speaker}: {text}")
    rep = lint.Report()
    lint.check_rows("en", ja, layout, rep)
    assert [e.split(":")[0] for e in rep.errors] == ["day01.tsv"] and "A:000:00" in rep.errors[0]
    assert "effects differ" in rep.errors[0]


def test_choice_keeps_its_rows_unwrapped_and_a_number_field_is_four_words(tmp_path, monkeypatch):
    # Catches: a choice list wrapped like dialogue or linted without its fixed row count (the EBOOT
    # preset fixes the option count), and {num:var} encoded as one bare word instead of the 4-word field.
    from boku4 import lint, textcodec

    monkeypatch.setattr(translation, "ROOT", tmp_path)
    (tmp_path / "en").mkdir()
    (tmp_path / "en" / "day01.tsv").write_text(
        "id\tspeaker\ttext\nA:000:00\t\tYes{n}No{n}Maybe\nB:000:00\t\tYes{n}No\nC:000:00\t\tLeft: {num:5E}\n",
        encoding="utf-8")
    (tmp_path / "en" / "status.tsv").write_text(
        "id\tstatus\nA:000:00\tdrafted\nB:000:00\tdrafted\nC:000:00\tdrafted\n", encoding="utf-8")
    ids = ["A:000:00", "B:000:00", "C:000:00"]
    ja = translation.Japanese(text={"A:000:00": "{G:1}{n}{G:2}{n}{G:3}", "B:000:00": "{G:1}{n}{G:2}{n}{G:3}",
                                    "C:000:00": "{G:4}{num:5E}"},
                              voice={}, group={i: i for i in ids}, members={i: [i] for i in ids},
                              order=ids, day={}, choice={"A:000:00", "B:000:00"})
    cm = {ch: 0x100 + k for k, ch in enumerate("YesNoMaybLft: ")}
    table = bytearray(2048)
    for ch, c in cm.items():
        table[c] = 0x80 | 4 if ch == " " else 8
    layout = translation.Layout(cm, vwf.Widths(bytes(table)),
                                vwf.Box(x=0, y=0, line_pitch=18, max_width=20, lines_per_page=3,
                                        fixed_advance=18), "{speaker}: {text}")
    out = translation.texts_for_build("en", ja, layout, log=lambda *_: None)
    assert out["A:000:00"].count("{n}") == 2 and "{p:" not in out["A:000:00"]     # narrow box, still 3 rows
    field = translation.cells("{num:5E}", cm)
    assert field == textcodec.number_field(0x5E) == [0x800A, 0x5E, 0x8007, 0x8007]
    rep = lint.Report()
    lint.check_rows("en", ja, layout, rep)
    choice_errs = [e for e in rep.errors if "A:000:00" in e or "B:000:00" in e]
    assert len(choice_errs) == 1 and "B:000:00" in choice_errs[0] and "3 rows" in choice_errs[0]


def test_system_s_row_wraps_to_max_px_and_an_l_item_never_wraps_but_lint_flags_it():
    # Catches: a system string ignoring its section's max_px (still one long row), an L list item being
    # wrapped (its item count is fixed, so a break would shift the list), or lint missing a too-wide L item.
    cm = {ch: 0x100 + k for k, ch in enumerate("abc ")}
    table = bytearray(2048)
    for ch, c in cm.items():
        table[c] = 0x80 | 4 if ch == " " else 10
    layout = translation.Layout(cm, vwf.Widths(bytes(table)),
                                vwf.Box(x=0, y=0, line_pitch=18, max_width=400, lines_per_page=3, fixed_advance=18),
                                "{speaker}: {text}", {"ITEM": {"max_px": 50, "max_lines": 2}})
    row = translation.Row("x", "", "aaa bbb ccc aaa", "f", 1)
    s_id, l_id = "ITEM:000:000", "ITEM:028:000"  # ITEM children 0-27 are S, 28-30 are L (boku4.systext)
    words, problems = translation.system_fit(row, layout, s_id)
    assert words.count(vwf.NEWLINE) == 3 and vwf.PAGE not in words
    assert problems and "max_lines" in problems[0]  # 4 rows needed, 2 allowed
    words, problems = translation.system_fit(row, layout, l_id)
    assert vwf.NEWLINE not in words and problems and "max_px" in problems[0]
    layout.system.clear()  # no max_px: unchanged, unwrapped
    assert vwf.NEWLINE not in translation.system_words(row, layout, s_id)
    # Catches: a choice row wider than the English choice box (asm/choice.asm), checked per {n} row.
    layout.choice_px = 50
    assert translation.choice_problems(translation.Row("x", "", "ab{n}aaa bbb", "f", 1), layout) == [
        "choice row 1 is 64px, wider than max_px 50"]


def test_centred_system_text_gets_a_marker_per_line_with_the_japanese_width_and_others_get_none():
    # Catches: a centred menu line built without its CENTRE marker (it sits at the Japanese x), the
    # marker carrying the wrong Japanese width (number fields, colour tags), or markers leaking into
    # children the section does not centre (they would shift a left-aligned list).
    cm = {ch: 0x100 + k for k, ch in enumerate("ab ")}
    layout = translation.Layout(cm, vwf.Widths(bytes(2048)),
                                vwf.Box(x=0, y=0, line_pitch=18, max_width=400, lines_per_page=3, fixed_advance=18),
                                "{speaker}: {text}", {"DIAL": {"centre": [2]}})
    assert translation.ja_cells("{G:1}{G:2}{color}{G:3}{/color}{n}{G:4}{num:5E}{G:5}") == 5
    assert translation.centred(layout, "DIAL:002:000") and not translation.centred(layout, "DIAL:001:000")
    words = translation.add_centre([cm["a"], vwf.NEWLINE, cm["b"]], 5)
    assert words == [translation.CENTRE + 5, cm["a"], vwf.NEWLINE, translation.CENTRE + 5, cm["b"]]


def test_key_rows_keep_the_japanese_gaps_and_the_save_title_slots_count_ten_per_line(tmp_path, monkeypatch):
    # Catches: a keyboard row whose keys or gaps drift from the Japanese (the typed key index, and with it
    # the save title and the cover sprite, would point at the wrong key), a gap given a KEY marker, and the
    # UTF-8 slots numbered by row instead of 10 per keyboard line (a right block continues its left block), and slots
    # written at table + 4n instead of where the game's pointer for the index points.
    cm = {ch: 0x100 + k for k, ch in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ123456789")}
    layout = translation.Layout(cm, vwf.Widths(bytes(2048)),
                                vwf.Box(x=0, y=0, line_pitch=18, max_width=400, lines_per_page=3, fixed_advance=18),
                                "{speaker}: {text}", {"NENT": {"keys": [20]}})
    ja = "{G:0B5}{G:000}{G:0B7}{G:000}{G:0B9}"
    good = translation.Row("NENT:002:020", "", "A{G:000}B{G:000}C", "f", 1)
    bad = translation.Row("NENT:002:020", "", "AB{G:000}{G:000}C", "f", 1)
    assert not translation.key_problems(good, layout, good.id, ja)
    assert translation.key_problems(bad, layout, bad.id, ja)
    assert translation.add_keys([cm["A"], 0, cm["B"]]) == [translation.KEY, cm["A"], 0, translation.KEY, cm["B"]]

    monkeypatch.setattr(translation, "ROOT", tmp_path)
    (tmp_path / "en").mkdir()
    letters = iter("ABCDEFGHIJKLMNOPQRSTUVWXYZ" * 7)
    rows = {11: "123456789", 12: "ABCDEFGHI"}
    for k in range(13, 49):
        rows[k] = "".join(next(letters) for _ in range(5))
    rows[20] = "K{G:000}L{G:000}M"      # first page, line 4, right block: 3 keys
    (tmp_path / "en" / "sys-nent.tsv").write_text(
        "id\tspeaker\ttext\n" + "".join(f"NENT:002:{k:03d}\t\t{t}\n" for k, t in rows.items()), encoding="utf-8")
    slot = translation.name_slots("en", cm)
    assert slot[8] == b"9" and slot[9] == b"" and slot[18] == b"I" and slot[19] == b""
    assert slot[20:30] == [c.encode() for c in rows[13] + rows[14]]          # line 1: left then right block
    assert slot[50:60] == [c.encode() for c in rows[19]] + [b"K", b"L", b"M", b"", b""]   # gaps drop, blanks at the end
    # the game reads index n through its own pointer (blanks share a slot), not at table + 4n
    writes = translation.name_slot_writes([b"A", b"", b""], [0x08AB2434, 0x08AB2438, 0x08AB2438])
    assert writes[0] == (0x08AB2434, b"A\0\0\0") and len(writes) == 2


def test_override_in_an_earlier_file_does_not_take_the_shared_group():
    # Catches: S08 part 9 regression. CONF:002:005 ({empty}, in sys-conf.tsv) loaded before the group's own
    # row DIAL:003:005 ("5", sys-dial.tsv) became the group's English and blanked every shared "5".
    from types import SimpleNamespace

    from boku4 import translation

    ja = SimpleNamespace(group={"DIAL:003:005": "h", "CONF:002:005": "h", "MONK:032:005": "h"},
                         members={"h": ["DIAL:003:005", "CONF:002:005", "MONK:032:005"]})
    conf = translation.Row("CONF:002:005", "", "{empty}", "sys-conf.tsv", 1)
    dial = translation.Row("DIAL:003:005", "", "5", "sys-dial.tsv", 1)
    by_group, override = translation.split_overrides([conf, dial], ja)
    assert by_group["h"] is dial and override == {"CONF:002:005": conf}


def test_dash_warns_unless_row_has_dash_note_and_status_set_is_gated(tmp_path, monkeypatch):
    # Catches: an em/en dash slipping into the English without a warning (D-014), a `# DASH` note not
    # silencing it, `status --set` overwriting rows at reviewed+ without --force, or giving an empty row
    # a status above undrafted.
    from boku4 import lint

    monkeypatch.setattr(translation, "ROOT", tmp_path)
    (tmp_path / "en").mkdir()
    dash, en = chr(0x2014), chr(0x2013)
    (tmp_path / "en" / "day01.tsv").write_text(
        f"id\tspeaker\ttext\nA:000:00\t\ta{dash}b\nB:000:00\t\ta{en}b\n# DASH cut off\n"
        "C:000:00\t\tfine\nD:000:00\t\t\nE:000:00\t\tfine\n",
        encoding="utf-8", newline="\n")
    (tmp_path / "en" / "status.tsv").write_text(
        "id\tstatus\nA:000:00\tdrafted\nB:000:00\tdrafted\nC:000:00\treviewed\nD:000:00\tundrafted\n"
        "E:000:00\tdrafted\n", encoding="utf-8", newline="\n")
    ids = ["A:000:00", "B:000:00", "C:000:00", "D:000:00", "E:000:00"]
    ja = translation.Japanese(text={i: "x" for i in ids}, voice={}, group={i: i for i in ids},
                              members={i: [i] for i in ids}, order=[], day={})
    cm = {ch: 0x100 + k for k, ch in enumerate(f"abfine {dash}{en}")}
    table = bytearray(2048)
    for c in cm.values():
        table[c] = 8
    layout = translation.Layout(cm, vwf.Widths(bytes(table)),
                                vwf.Box(x=0, y=0, line_pitch=18, max_width=400, lines_per_page=3,
                                        fixed_advance=18), "{speaker}: {text}")
    rep = lint.Report()
    lint.check_rows("en", ja, layout, rep)
    dashed = [m for m in rep.warnings if "D-014" in m]
    assert len(dashed) == 1 and "A:000:00" in dashed[0]          # B has a # DASH note
    assert lint.stats_lines("en")[1] == "dash rows: 2 with an em or en dash, 1 without `# DASH`"

    res = translation.set_status("en", ["day01.tsv"], "checked")
    assert res == {"set": 3, "skipped": 1, "refused": 1}          # C at reviewed skipped, D empty refused
    st = translation.load_status("en")
    assert list(st) == ids and st["C:000:00"] == "reviewed" and st["D:000:00"] == "undrafted"
    assert st["A:000:00"] == "checked"
    assert translation.set_status("en", ["C:000:00"], "drafted", force=True)["set"] == 1
    assert translation.load_status("en")["C:000:00"] == "drafted"

    # Catches: `lock` writing a digest lint can't match, double-locking a row, or locking an empty row.
    assert translation.lock("en", ["A:000:00", "A:000:00"], "D-009.8") == (1, 0)
    assert translation.lock("en", ["A:000:00"], "D-009.8") == (0, 1)
    rep = lint.Report()
    lint.check_rows("en", ja, layout, rep)
    assert not [m for m in rep.errors if "locked" in m]
    try:
        translation.lock("en", ["D:000:00"], "D-009.8")
        raise AssertionError("an empty row was locked")
    except ValueError:
        pass


def test_added_content_check_reads_kanji_and_fullwidth_numbers_but_still_flags_absent_ones():
    # Catches: "numbers not in the Japanese" warning firing when the Japanese writes the number in kanji
    from boku4 import lint

    def k(*cps):
        return "".join(map(chr, cps))
    positional = k(0x4e94, 0x3007)                      # 50
    classic = [(k(0x4e8c, 0x5341, 0x56db), "24"), (k(0x5341, 0x56db), "14"), (k(0x4e03, 0x5341, 0x4e94), "75"),
               (k(0x767e), "100"), (k(0x4e8c, 0x767e, 0x4e94, 0x5341), "250"), (k(0x5343), "1000"),
               (k(0x4e09, 0x5341), "30")]
    assert lint._digits("50 yen", kanji=True) - lint._digits(positional, kanji=True) == {}
    for ja, n in classic:
        assert not lint._digits(n) - lint._digits("x" + ja, kanji=True), ja
    assert not lint._digits("7") - lint._digits(k(0xff17), kanji=True)          # full-width digit
    assert lint._digits("51") - lint._digits(positional, kanji=True)              # truly absent stays flagged


def test_render_draws_a_placeholder_for_a_character_without_a_glyph_and_reports_it():
    # Catches: `boku4 render` crashing on a row with a character the Latin font lacks (U+2122)
    from boku4 import reader

    r = reader.Renderer.__new__(reader.Renderer)
    r.layout = type("L", (), {"charmap": {"a": 1, "?": 2, " ": 3}})()
    row = translation.Row("X:1", "", "a" + chr(0x2122) + "{n}a", "f", 1)
    assert r._drawable(row).text == "a?{n}a"
    assert r.missing == [chr(0x2122)]


def test_page_break_lint_flags_extra_breaks_only_when_the_english_fits_without_them():
    # Catches: the S10 habit of ` // ` where the Japanese has no {p} passing lint, or the rule nagging a row
    # that overflows the Japanese page count anyway (a break at a sentence end beats the wrap's own split).
    from boku4 import lint
    cm = {ch: 0x100 + k for k, ch in enumerate("ab ")}
    table = bytearray(2048)
    for ch, c in cm.items():
        table[c] = 0x80 | 4 if ch == " " else 8
    layout = translation.Layout(cm, vwf.Widths(bytes(table)),
                                vwf.Box(x=0, y=0, line_pitch=18, max_width=40, lines_per_page=1,
                                        fixed_advance=18), "{speaker}: {text}")
    row = lambda t: translation.Row("A:000:00", "", t, "day01.tsv", 2)
    assert lint.page_break_problems(row("ab // ab"), "x", layout)          # fits one page without the break
    assert not lint.page_break_problems(row("ab // ab"), "x{p:120}y", layout)
    assert not lint.page_break_problems(row("aaaa // bbbb"), "x", layout)  # 2 pages anyway: break kept


def test_lint_fails_a_joke_name_row_that_lost_the_term_and_a_range_with_no_rows(tmp_path, monkeypatch):
    # Catches: a re-translation quietly flattening a locked joke name (D-010 Horse-face Filefish) or a
    # joke-names.tsv entry that points at ids that no longer exist.
    from boku4 import lint

    monkeypatch.setattr(translation, "ROOT", tmp_path)
    (tmp_path / "en").mkdir()
    (tmp_path / "en" / "day01.tsv").write_text(
        "id\tspeaker\ttext\nA:000:00\t\tA Horse-face // Filefish!\nA:000:01\t\tJust a filefish.\n", encoding="utf-8")
    (tmp_path / "en" / "joke-names.tsv").write_text(
        "term\tids\truling\nhorse-face filefish\tA:000:00-01\tD-010\nx\tZ:000-002\tD-010\n", encoding="utf-8")
    rep = lint.Report()
    lint.check_joke_names("en", translation.load("en"), rep)
    assert len(rep.errors) == 2
    assert "A:000:01" in rep.errors[0] and "Z:000-002 has no row" in rep.errors[1]


def test_subtitle_rows_fit_two_rows_and_take_no_pages():
    # Catches: a subtitle (S14) checked as dialogue (box width, page counts) instead of as one
    # on-screen cue: at most two 440 px rows, no ` // ` pages, the speaker never drawn.
    import pytest
    from boku4 import config, lint

    if not (config.BUILD / "font" / "widths.bin").is_file():
        pytest.skip("needs build/font/widths.bin from `boku4 font` (reads the disc)")
    layout = translation.Layout.load("en")
    ok = translation.Row("MOV:mv01:01", "Narrator", "When I was a kid, I loved the view from the train window.",
                         "movies.tsv", 2)
    assert lint.subtitle_problems(ok, layout) == []
    long = replace(ok, text=" ".join(["summer"] * 40))
    assert "rows" in lint.subtitle_problems(long, layout)[0]
    paged = replace(ok, text="Where are you going? // The sea?")
    assert "no pages" in lint.subtitle_problems(paged, layout)[0]


def test_apply_edits_changes_only_the_edited_row_and_refuses_a_stale_edit(tmp_path):
    # Catches: an edits merge that rewrites other rows or drops comments/line endings, or one that
    # silently overwrites a row someone changed since the edit was made (the conflict rule).
    from boku4 import edits

    body = "id\tspeaker\ttext\nA:0\tUncle\tHello.\n# NOTE keep me\nA:1\t\tBye.\n"
    (tmp_path / "day01.tsv").write_text(body, encoding="utf-8", newline="\n")
    (tmp_path / "status.tsv").write_text("id\tstatus\nA:0\trendered\nA:1\trendered\n", encoding="utf-8", newline="\n")
    rep = edits.apply([edits.Edit("A:0", "Hello.", "Hi there."), edits.Edit("A:1", "Goodbye.", "See you."),
                       edits.Edit("B:9", "x", "y")], tmp_path)
    assert rep.applied == 1 and len(rep.conflicts) == 2
    assert (tmp_path / "day01.tsv").read_text(encoding="utf-8") == body.replace("Hello.", "Hi there.")
    assert (tmp_path / "status.tsv").read_text(encoding="utf-8") == "id\tstatus\nA:0\tdrafted\nA:1\trendered\n"


def test_reader_edit_saves_one_row_asks_before_a_joke_row_and_exports_what_changed(tmp_path, monkeypatch):
    # Catches: the editable reader (S15) rewriting other rows or keeping the old status on save, saving a
    # `# JOKE` row without asking, or an export that `apply-edits` cannot replay on a fresh copy.
    import shutil
    from boku4 import edits, readedit

    monkeypatch.setattr(translation, "ROOT", tmp_path / "t")
    d = tmp_path / "t" / "en"
    d.mkdir(parents=True)
    body = "id\tspeaker\ttext\nA:0\tUncle\tHello.\nA:1\t\tBye.\n# JOKE a pun\n"
    (d / "day01.tsv").write_text(body, encoding="utf-8", newline="\n")
    (d / "status.tsv").write_text("id\tstatus\nA:0\treviewed\nA:1\treviewed\n", encoding="utf-8", newline="\n")
    fresh = tmp_path / "fresh"
    shutil.copytree(d, fresh)
    ed = readedit.Editor.__new__(readedit.Editor)
    ed.lang, ed.renderer = "en", None
    ed.layout = type("L", (), {"fmt": "{speaker}: {text}"})()
    ed.start = {r.id: r.text for r in translation.load("en")}
    assert ed.save("A:0", "Hi there.")["status"] == "drafted"
    assert "joke" in ed.save("A:1", "See ya.")["confirm"]
    assert ed.save("A:1", "See ya.", confirmed=True)["changed"] == 2
    assert (d / "day01.tsv").read_text(encoding="utf-8") == body.replace("Hello.", "Hi there.").replace("Bye.", "See ya.")
    edits.write(tmp_path / "e.tsv", ed.changes())
    rep = edits.apply(edits.read(tmp_path / "e.tsv"), fresh)
    assert rep.applied == 2 and not rep.conflicts
    assert (fresh / "day01.tsv").read_text(encoding="utf-8") == (d / "day01.tsv").read_text(encoding="utf-8")
