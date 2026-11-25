; Hello patch (S02): skip the boot logo screens.
;
; BumperMain (0x088A8400) makes four calls in a row, then switches to the
; "InitialStart" proc. The first call is setup that the title needs; the other
; three show the logos. We hook the first call, run it as usual, and when
; boku4_skip_logos is set we jump past the other three. The title screen then
; appears about 10 s sooner, which the harness can see and which shortens every
; automated boot.
;
; Tested in PPSSPP 1.20.4 (research/eboot.md): skipping the first call too
; leaves a black screen or crashes PPSSPP itself; keeping it is clean.
;
; It exercises every part of the pipeline: an in-place hook, code and data in
; our free space, and a displaced original instruction pair restored by a
; copy-from-original op.

BUMPER_CALL1     equ 0x088A8464  ; jal setup + its delay slot (2 instructions)
BUMPER_AFTER1    equ 0x088A846C  ; next instruction after that pair
BUMPER_LOGOS_END equ 0x088A8484  ; first instruction after the last logo call

hello_skip_logos:
    copyorig BUMPER_CALL1, 8      ; the displaced call, unchanged
    lui     at, hi(boku4_skip_logos)
    lbu     at, lo(boku4_skip_logos)(at)
    beqz    at, @@keep
    nop
    j       BUMPER_LOGOS_END
    nop
@@keep:
    j       BUMPER_AFTER1
    nop

boku4_skip_logos:
    .byte 1                       ; 1 = skip (dev builds); a release option comes later
    .align 4
hello_end:

.org BUMPER_CALL1
    j       hello_skip_logos
    nop

.org hello_end
