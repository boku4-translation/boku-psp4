; Brush strips of both sumo games (S12; textures/en/sumo.toml, eraser-sumo.toml).
;
; A strip is 22 px wider than the Japanese (the stacked English letters), so the dark plates behind the strips
; grow and the strips move left. Two columns: plate 178-302, strips at 186 and 242. One column: plate 195 or
; 197, strip at 213. The eraser game's strips are placed by data (kesidata.bin[2], `[[layout]]`); its plates and
; the bout number are code. The sumo plate call is 0x08957C04 (a1 = x, a2 = y, a3 = w, t0 = h), the eraser one
; 0x089A635C.

SU_PLATE2   equ 178
SU_PLATE2_W equ 124
SU_LEFT     equ 186
SU_RIGHT    equ 242
SU_PLATE1   equ 197
SU_PLATE1_W equ 86
SU_ONE      equ 213

ks_digit:                       ; s5 = bout number - 1: its cell is 54 px wide (was 32)
    sll     v0, s5, 6
    sll     v1, s5, 3
    subu    v0, v0, v1
    sll     v1, s5, 1
    subu    v0, v0, v1
    addu    s0, s0, v0
    j       0x089A6680
    addiu   a0, s0, 54          ; the cell's right edge

; cage_namew (S17): a1 = u16 name list, a2 = item index -> v0 = the item's width in px: our cells by the width
; table (asm/vwf.asm), other cells 16. Called where the cage view's header took the name's cell count x 16 to place
; the number after the name (0x0898E0F8). Walks the list like the game's counter 0x088E4E3C: 0x8000 / 0x8001 /
; 0x8002 end an item (no list terminator: the index stops it), 0x8003-0x8006 and 0x8008-0x800B take no room, any
; other control word counts as one cell.
cage_namew:
    andi    a2, a2, 0xFFFF
    move    v0, zero
    move    t0, zero                ; item being walked
    li      t3, vwf_widths
@@loop:
    lhu     t1, 0(a1)
    addiu   a1, a1, 2
    srl     t2, t1, 15
    beqz    t2, @@cell              ; a cell (sltiu can't test < 0x8000: its immediate sign-extends)
    xori    t2, t1, 0x8000
    sltiu   t2, t2, 3
    beqz    t2, @@ctl
    nop
    beq     t0, a2, @@done          ; 0x8000-0x8002: the end of item t0
    nop
    b       @@loop
    addiu   t0, t0, 1
@@ctl:
    andi    t4, t1, 0x7FFF          ; the control word's number
    addiu   t2, t4, -3
    sltiu   t2, t2, 4
    bnez    t2, @@loop              ; 0x8003-0x8006
    addiu   t2, t4, -8
    sltiu   t2, t2, 4
    bnez    t2, @@loop              ; 0x8008-0x800B
    nop
@@cell:
    bne     t0, a2, @@loop
    nop
    sltiu   t2, t1, 0x800
    beqz    t2, @@fixed
    addu    t2, t3, t1
    lbu     t2, 0(t2)
    andi    t2, t2, 0x7F
    bnez    t2, @@add
    nop
@@fixed:
    li      t2, 16
@@add:
    b       @@loop
    addu    v0, v0, t2
@@done:
    jr      ra
    nop

sumo_end:

; team score: digit, WIN, digit, LOSS; with draws a second column on the left
.org 0x08958420 :: addu v0, v0, v1          ; draws digit: 40 px cells (was 24)
.org 0x08958424 :: sll t1, t1, 6            ; big digits: 64 px cells (was 32)
.org 0x0895842C :: sll fp, t3, 6
.org 0x089584B0 :: addiu a3, zero, 112      ; plate with draws
.org 0x089584B8 :: addiu a1, zero, 180
.org 0x089584BC :: addiu a3, zero, 70       ; plate without
.org 0x089584C0 :: addiu a1, zero, 205
.org 0x089584E4 :: addiu s0, zero, 232      ; column x with draws
.org 0x089584E8 :: addiu v0, zero, SU_ONE
.org 0x0895854C :: addiu t1, zero, 64
.org 0x08958578 :: addiu t1, zero, 64
.org 0x0895862C :: addiu t0, zero, SU_LEFT
.org 0x08958664 :: addiu a3, zero, SU_LEFT
.org 0x0895866C :: addiu t1, zero, 40

; "Boku wins", "Boku loses"
.org 0x0895872C :: addiu a1, zero, SU_PLATE1
.org 0x08958734 :: addiu a3, zero, SU_PLATE1_W
.org 0x08958770 :: addiu t0, zero, SU_ONE

; the order of the team bouts, the rematch
.org 0x089588E8 :: addiu a1, zero, SU_PLATE1
.org 0x089588F0 :: addiu a3, zero, SU_PLATE1_W
.org 0x0895892C :: addiu t0, zero, SU_ONE

; tournament title and round
.org 0x08958A9C :: addiu a1, zero, SU_PLATE2
.org 0x08958AA4 :: addiu a3, zero, SU_PLATE2_W
.org 0x08958ADC :: addiu t0, zero, SU_RIGHT
.org 0x08958B24 :: addiu t0, zero, SU_LEFT

; winning move and its name; the draw strip
.org 0x089599B4 :: addiu a1, zero, SU_PLATE2
.org 0x089599BC :: addiu a3, zero, SU_PLATE2_W
.org 0x08959AD8 :: addiu a1, zero, SU_PLATE2
.org 0x08959AE0 :: addiu a3, zero, SU_PLATE2_W
.org 0x08959A08 :: addiu t0, zero, SU_RIGHT
.org 0x08959A4C :: addiu t0, zero, SU_LEFT
.org 0x08959B24 :: addiu t0, zero, SU_ONE

; eraser sumo: bout number and "match", "evenly matched", winner and name
.org 0x089A6670 :: j ks_digit :: nop
.org 0x089A66FC :: addiu t0, t0, 54
.org 0x089A72F0 :: addiu a1, zero, 195
.org 0x089A72F8 :: addiu a3, zero, 90
.org 0x089A7310 :: addiu a2, zero, SU_ONE
.org 0x089A7380 :: addiu a1, zero, 195
.org 0x089A7388 :: addiu a3, zero, 90
.org 0x089A73B4 :: addiu a1, zero, SU_PLATE2
.org 0x089A73BC :: addiu a3, zero, SU_PLATE2_W
.org 0x089A7448 :: addiu a1, zero, SU_PLATE2
.org 0x089A7450 :: addiu a3, zero, SU_PLATE2_W

; eraser sumo, the Practice / For Keeps box (0x089A7DF8): 28 px wider for "For Keeps" (S12, owner review). Its
; right corners and edge are layout records (textures/en/eraser-sumo.toml).
.org 0x089A7E0C :: addiu a3, zero, 71 + 28      ; the dark fill's width
.org 0x089A7E60 :: addiu a2, zero, 64 + 28      ; the top and bottom edges' stretched width

; bug base, the cage view's header (0x0898DFEC, S17): size digits, the mm sprite (msumo[0] sprite 31), the
; month, LABL "/", the day, LABL "Caught". "Caught" is 48 px against the Japanese 32, so at x 433 it ran off
; the screen; the whole right-hand group moves 26 px left and "Caught" ends at 455 (the name starts at 24).
CAGE_DX equ 26
; the number after the name: x = the name's width + 41 (was its cell count x 16 + 41; an English name of 18 letters
; put it at x 329, under the mm)
.org 0x0898E0F8 :: jal cage_namew
.org 0x0898E104 :: nop  ; was sll v0, v0, 4 (cells to px)
.org 0x0898E138 :: addiu a2, zero, 0x143 - CAGE_DX  ; size, 3 digits
.org 0x0898E140 :: addiu a2, zero, 0x14D - CAGE_DX  ; 2 digits
.org 0x0898E144 :: addiu v0, zero, 0x157 - CAGE_DX  ; 1 digit
.org 0x0898E170 :: addiu a3, zero, 0x163 - CAGE_DX  ; mm
.org 0x0898E190 :: addiu a2, zero, 0x182 - CAGE_DX  ; month
.org 0x0898E1B4 :: addiu a2, zero, 0x18D - CAGE_DX  ; "/"
.org 0x0898E1C8 :: addiu v0, zero, 0x1A1 - CAGE_DX  ; day, 1 digit
.org 0x0898E1CC :: addiu a2, zero, 0x19C - CAGE_DX  ; 2 digits
.org 0x0898E1F4 :: addiu a2, zero, 0x1B1 - CAGE_DX  ; "Caught"

.org sumo_end
