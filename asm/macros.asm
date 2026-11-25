; Shared macros for the EBOOT patch.

; copyorig addr, size
; Re-run original instructions that a hook displaced. armips copies them from the
; local base ELF so the dev build runs; the build reads the COPYORIG notice and
; turns the range into a "copy from original" op, so the patch record never
; holds the original bytes. Only copy position-independent code or j/jal (the
; load base is fixed, so absolute jump targets stay valid). Never copy a branch.
.macro copyorig, addr, size
  .notice "COPYORIG " + tohex(org(), 8) + " " + tohex(addr, 8) + " " + tohex(size, 4)
  .incbin BASE_ELF, addr - HEADERSIZE, size
.endmacro
