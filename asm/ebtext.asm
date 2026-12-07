; EBOOT text (S08): the save dialog strings, the beetle names and the Yes/No choice, in English.
;
; The strings are fixed-size spots in the EBOOT's data: UTF-8 for the PSP firmware's save dialogs and
; the beetle-name pointer table, u16 glyph cells for the Yes/No. They are translation data, written by
; Python after the code record (src/boku4/tldata.py from ebtext.patches; docs/payload-format.md): each
; in-place string NUL-padded to its full budget so no Japanese tail remains; the beetle names go in the
; translation area and their table at 0x08AA7384 is repointed, so they need not fit the Japanese bytes.
; Untranslated texts are not written (the game keeps its own). Addresses and budgets: research/surfaces.md.
; No code.
