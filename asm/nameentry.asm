; Name entry (S08, D-007.3): the save title's text for each name key.
;
; The name is stored as key indices; the save dialogs turn it into the save title through a pointer per
; index (200 at 0x08AC0658) into small UTF-8 slots from 0x08AB2434 to 0x08AB272C (several indices share
; a blank slot). `boku4 build --lang` writes build/nameentry/slots.asm (translation.name_slots_asm): per
; slot a `.org` and our text, NUL-padded to the slot's room. A build without a language deletes it and
; the game's table stays. (A generated .include, not an .incbin: armips reads an .incbin's file even
; inside a false .if.)

.if fileexists("build/nameentry/slots.asm")
nameentry_end:
.include "build/nameentry/slots.asm"
.org nameentry_end
.endif
