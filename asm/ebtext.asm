; EBOOT text (S08): the save dialog strings, the beetle names and the Yes/No choice, in English.
;
; The strings are fixed-size spots in the EBOOT's data: UTF-8 for the PSP firmware's save dialogs and
; the beetle-name pointer table, u16 glyph cells for the Yes/No. `boku4 build --lang` writes
; build/ebtext/ebtext.asm (src/boku4/ebtext.py): per translated text a `.org <address>` and its bytes,
; NUL-padded to the full budget so no Japanese tail remains. Untranslated texts are not written (the game
; keeps its own). A build without a language deletes the file. Addresses and budgets: research/surfaces.md.
; The data sits over original data, so this file only writes (armips overwrites; the patch record keeps our bytes).

.if fileexists("build/ebtext/ebtext.asm")
ebtext_end:
.include "build/ebtext/ebtext.asm"
.org ebtext_end
.endif
