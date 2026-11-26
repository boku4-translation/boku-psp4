from boku4 import translation, vwf


def test_row_covers_its_whole_japanese_group_and_overrides_stay_local(tmp_path, monkeypatch):
    # Catches: a translated row reaching only its own id (identical Japanese lines elsewhere stay
    # untranslated), or a per-id override leaking into the rest of its group.
    monkeypatch.setattr(translation, "ROOT", tmp_path)
    (tmp_path / "en").mkdir()
    (tmp_path / "en" / "day01.tsv").write_text(
        "id\tspeaker\ttext\nA:000:00\tMom\tHi\n# NOTE a note\nB:000:00\t\tYo\nA:000:02\t\tHo\n",
        encoding="utf-8")
    ja = translation.Japanese(text={}, voice={}, group={"A:000:00": "g1", "A:000:01": "g1",
                                                        "A:000:02": "g1", "B:000:00": "g2"},
                              members={"g1": ["A:000:00", "A:000:01", "A:000:02"], "g2": ["B:000:00"]},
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
                   "B:000:00": enc("Yo")}
    assert translation.load("en")[0].comments == [("NOTE", "a note")]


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
