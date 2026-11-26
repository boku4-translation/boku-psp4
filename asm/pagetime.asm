; Page display time (S07): every timed dialogue page stays up long enough to read.
;
; In timed (voiced) mode the message object auto-turns a page after its 0x8002 N
; parameter: N / speed ticks (speed = 2.0, 30 ticks a second, so N is in 1/60 s).
; The last page has no parameter; the event script closes the message when the
; voice has ended and the last page is up (research/renderer.md, "Page timing").
; English pages hold more text than the Japanese pages the voice was timed for, so:
;
;   1. Each page's time becomes max(N / speed, a reading minimum for its n cells):
;      PT_BASE_TICKS + n * PT_TICKS_PER_CELL_X2 / 2 ticks (1 s + 1.5 ticks a cell,
;      about 20 characters a second). The last page gets the same minimum (its N
;      counts as 0). (The engine ships an unused length formula, 0x088E73AC,
;      2 n + 10 ticks; it is slower than English reading.) V1 may tune the two
;      constants.
;   Pressing a button switches the message to manual (flag 0x01 off), and pages
;   then turn on the press as in the original, so the minimum never traps the player.
;   2. The script's "last page is up" check (one call site, the voice-end wait)
;      also waits for the last page's minimum (message flag 0x10, which the
;      engine's own tick clears when the page time runs out).
; Untimed messages (button to advance) are unchanged: the tick ignores page
; times there, and the other callers of the last-page check are not touched.
; (armips symbols are case-insensitive: equates and labels must differ by more than case.)

ADDR_PAGE_PARSE   equ 0x088E7680   ; a0 = msg, a1 = page start, a2 -> u16 ticks; v0 = next page or 0
ADDR_CALL_NEXT    equ 0x088E7780   ; jal 0x088E7680 (turn to the next page)
ADDR_CALL_OPEN    equ 0x088E7A08   ; jal 0x088E7680 (open a message)
PT_BASE_TICKS        equ 30        ; 1 s at 30 ticks a second
PT_TICKS_PER_CELL_X2 equ 3         ; 1.5 ticks a cell
ADDR_SCRIPT_LAST  equ 0x0881F798   ; jal 0x088E6F98 (last page up?), in the voice-end wait

; pt_parse: the engine's page parse, then raise its time to the length minimum.
pt_parse:
    addiu   sp, sp, -0x20
    sw      ra, 0x10(sp)
    sw      a1, 0x14(sp)
    jal     ADDR_PAGE_PARSE
    sw      a2, 0x18(sp)
    sw      v0, 0x1c(sp)
    lw      a2, 0x18(sp)
    beqz    a2, @@done
    lw      t0, 0x14(sp)            ; count the page's cells (control words other than
    move    t1, zero                ; the page/string ends are skipped)
@@count:
    lhu     t2, 0(t0)
    ori     t3, zero, 0x8000
    beq     t2, t3, @@counted
    ori     t3, zero, 0x8002
    beq     t2, t3, @@counted
    ori     t3, zero, 0x800B
    beq     t2, t3, @@counted
    srl     t3, t2, 15              ; 1 for a control word
    xori    t3, t3, 1
    addu    t1, t1, t3
    b       @@count
    addiu   t0, t0, 2
@@counted:
    li      t2, PT_TICKS_PER_CELL_X2
    mult    t1, t2
    mflo    v0
    srl     v0, v0, 1
    addiu   v0, v0, PT_BASE_TICKS
    lw      a2, 0x18(sp)
    lhu     t0, 0(a2)
    sltu    t1, t0, v0
    bnezl   t1, @@done
    sh      v0, 0(a2)
@@done:
    lw      v0, 0x1c(sp)
    lw      ra, 0x10(sp)
    jr      ra
    addiu   sp, sp, 0x20

; pt_last_ready: 1 when the last page is up (flag 0x02 clear) and its time has run out
; (flag 0x10 clear). a0 = msg.
pt_last_ready:
    lbu     v0, 0x2c(a0)
    andi    v0, v0, 0x12
    jr      ra
    sltiu   v0, v0, 1
pagetime_end:

.org ADDR_CALL_NEXT
    jal     pt_parse
.org ADDR_CALL_OPEN
    jal     pt_parse
.org ADDR_SCRIPT_LAST
    jal     pt_last_ready

.org pagetime_end
