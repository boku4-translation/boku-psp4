; Name entry (S08, D-007.3): the save title's text for each name key.
;
; The name is stored as key indices; the save dialogs turn it into the save
; title through a pointer per index (0x08AC0658) into 200 four-byte UTF-8 slots
; at 0x08AB2434 (research/surfaces.md "Name entry"). `boku4 build --lang`
; writes our slots (from the NENT key rows) to build/nameentry/utf8.bin; a build
; without a language leaves the game's table alone.

NAME_UTF8      equ 0x08AB2434

.if fileexists("build/nameentry/utf8.bin")
  .if filesize("build/nameentry/utf8.bin") != 800
    .error "build/nameentry/utf8.bin must be 200 slots of 4 bytes"
  .endif
nameentry_end:
.org NAME_UTF8
    .incbin "build/nameentry/utf8.bin"
.org nameentry_end
.endif
