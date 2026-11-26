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
