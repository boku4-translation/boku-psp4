; VWF (S06): horizontal English dialogue with proportional glyph advance.
;
; The text engine already has a horizontal layout routine next to the vertical
; one the dialogue uses (research/renderer.md). We switch the dialogue's text
; item to horizontal, move it to the English box, and give the horizontal
; routine a per-cell advance from our width table:
;
;   width[cell] == 0      not our cell: keep the item's fixed advance (Japanese
;                         layout is unchanged everywhere)
;   width[cell] 1..127    our glyph: advance by that many px
;   width[cell] & 0x80    our blank glyph (space): advance, draw nothing, so it
;                         costs no sprite
;
; Wrapping and paging are done offline by the build (src/boku4/vwf.py mirrors
; this layout), so the asm never measures text.

; --- message open (0x088E72B0): position, direction and spacing -------------
MSG_SET_Y      equ 0x088E72C4   ; addiu s2, zero, 14    (y, modes 1 and 2)
MSG_SET_X2     equ 0x088E72C8   ; addiu s1, zero, 64    (x, mode 2)
MSG_SET_X1     equ 0x088E72E8   ; addiu s1, zero, 454   (x, mode 1)
MSG_SET_GAPX   equ 0x088E7334   ; addiu v0, zero, 4     (extra advance -> arg [0x10])
MSG_STORE_GAPY equ 0x088E7360   ; sw zero, 0x14(sp)     (extra line pitch)
MSG_STORE_VERT equ 0x088E7350   ; sw t5, 0x1c(sp)       (1 = vertical item)

; --- horizontal layout routine (0x088E33A8) --------------------------------
HL_LOOP        equ 0x088E3414   ; loop head: expects v1 = string, s2 = index
HL_REMAP_CALL  equ 0x088E34D0   ; jal remap (0x088E333C), delay: move a0, s3
HL_REMAP       equ 0x088E333C
HL_ADVANCE     equ 0x088E3590   ; addu v0, s4, s7 / seh s4, v0  (pen x += advance)

EN_X           equ 16           ; left edge of the English text
EN_Y           equ 196          ; top of the first line's cells
EN_GAP         equ 2            ; line pitch 16 + 2; fixed advance (cells not ours) 16 + 2

CENTRE         equ 0x8040       ; + n (n < 64): centre the next line on n fixed-advance cells
KEY            equ 0x8080       ; the next cell is a key: centred in one fixed advance (name entry)
DARK_SUM       equ 0x180        ; item colour R + G + B below this: draw our plain twins (latinfont.build_twins)
SHADOW         equ 0xC0000000   ; the colour (ABGR) of a text's drop-shadow copy, drawn under the light text

; sum = the item's R + G + B; a drop shadow counts as light, so it uses the light text's glyphs and widths: its
; twins would sit on a font page that is drawn after (over) the light text. s0 = item.
.macro vwf_shadow, sum, tmp
    lw      tmp, 0x18(s0)
    lui     at, hi(SHADOW)
    bne     tmp, at, @@notshadow
    nop
    addiu   sum, sum, DARK_SUM
@@notshadow:
.endmacro

; vwf_pre: replaces the remap call. a1 = cell, a0 = text system (from the delay
; slot). Blank cells of ours advance the pen and go straight to the next cell.
; A CENTRE marker (vwf_centre) moves the pen and draws nothing.
vwf_pre:
    srl     t0, a1, 6
    xori    t0, t0, CENTRE >> 6
    beqz    t0, vwf_centre
    xori    t0, a1, KEY
    beqz    t0, vwf_key
    nop
    sltiu   t0, a1, 0x800
    beqz    t0, @@draw
    lui     t0, hi(vwf_widths)
    addu    t0, t0, a1
    lbu     t0, lo(vwf_widths)(t0)
    andi    t1, t0, 0x80
    beqz    t1, @@draw
    andi    t0, t0, 0x7F
    addu    v0, s4, t0
    seh     s4, v0
    addiu   s2, s2, 1
    j       HL_LOOP
    lw      v1, 8(s0)
@@draw:
    sltiu   t0, a1, 0x800         ; dark text (R + G + B < DARK_SUM) draws our plain twin
    beqz    t0, @@go
    lbu     t0, 0x18(s0)
    lbu     t1, 0x19(s0)
    addu    t0, t0, t1
    lbu     t1, 0x1A(s0)
    addu    t0, t0, t1
    vwf_shadow t0, t1
    sltiu   t0, t0, DARK_SUM
    beqz    t0, @@go
    sll     t1, a1, 1
    lui     t0, hi(vwf_twins)
    addu    t0, t0, t1
    lhu     t0, lo(vwf_twins)(t0)
    movn    a1, t0, t0
@@go:
    j       HL_REMAP              ; tail call; ra already returns into the loop
    nop

; vwf_centre: menus place each line at a fixed x computed for the Japanese
; (n full-width cells centred on the box: research/renderer.md "Menu text").
; The build puts CENTRE + n before such a line; here the pen moves right by
; (n * fixed advance - the line's width) / 2, measured like the layout does
; (our cells from the width table, other cells the fixed advance, control
; words nothing) up to the next 0x8000-0x8002. a1 = the marker, s0 = item,
; s2 = its index, s4 = pen x, s7 = fixed advance.
vwf_centre:
    lbu     t4, 0x18(s0)          ; t6 = 1: dark text, measured by its plain twins
    lbu     t6, 0x19(s0)
    addu    t4, t4, t6
    lbu     t6, 0x1A(s0)
    addu    t4, t4, t6
    vwf_shadow t4, t6
    sltiu   t6, t4, DARK_SUM
    andi    t0, a1, 0x3F
    mult    t0, s7
    mflo    t0                    ; t0 = the Japanese width, minus ours as we go
    lw      t1, 8(s0)
    sll     t2, s2, 1
    addu    t1, t1, t2
    addiu   t1, t1, 2             ; the cell after the marker
    li      t5, vwf_widths
@@next:
    lhu     t2, 0(t1)
    srl     t3, t2, 15
    bnez    t3, @@ctl             ; a control word
    addiu   t1, t1, 2
    sltiu   t3, t2, 0x800
    beqz    t3, @@fixed
    sll     t3, t2, 1
    beqz    t6, @@wid
    lui     t4, hi(vwf_twins)
    addu    t4, t4, t3
    lhu     t4, lo(vwf_twins)(t4)
    movn    t2, t4, t4
@@wid:
    addu    t3, t5, t2
    lbu     t3, 0(t3)
    andi    t3, t3, 0x7F
    bnez    t3, @@sub
    nop
@@fixed:
    move    t3, s7
@@sub:
    j       @@next
    subu    t0, t0, t3
@@ctl:
    sltiu   t3, t2, 0x8003        ; 0x8000-0x8002 end the line
    beqz    t3, @@next
    nop
    sra     t0, t0, 1
    addu    v0, s4, t0
    seh     s4, v0
    addiu   s2, s2, 1
    j       HL_LOOP
    lw      v1, 8(s0)

; vwf_key: the name-entry keyboard draws each key as a cell of a row string,
; and its cursor moves on the fixed grid. A KEY marker before a cell moves the
; pen right by (fixed advance - the cell's width) / 2; vwf_advance then ends
; the cell at a full fixed advance. a1 = the marker, s0 = item, s2 = index.
vwf_key:
    lw      t1, 8(s0)
    sll     t2, s2, 1
    addu    t1, t1, t2
    jal     @vwf_cellw            ; t0 = width of the cell after the marker
    lhu     a1, 2(t1)
    subu    t0, s7, t0
    sra     t0, t0, 1
    addu    v0, s4, t0
    seh     s4, v0
    addiu   s2, s2, 1
    j       HL_LOOP
    lw      v1, 8(s0)

; @vwf_cellw: t0 = the advance of cell a1 (our width, else the fixed s7).
; Uses t0 and t3 only. Called from vwf_key, whose caller's ra is not needed
; again (vwf_key leaves through HL_LOOP, not jr ra).
; Dark text measures its plain twin (t4 = the cell measured).
@vwf_cellw:
    sltiu   t3, a1, 0x800
    beqz    t3, @@fixed
    lbu     t0, 0x18(s0)
    lbu     t3, 0x19(s0)
    addu    t0, t0, t3
    lbu     t3, 0x1A(s0)
    addu    t0, t0, t3
    vwf_shadow t0, t3
    sltiu   t0, t0, DARK_SUM      ; t0 = 1: dark text
    sll     t3, a1, 1
    lui     t4, hi(vwf_twins)
    addu    t4, t4, t3
    lhu     t4, lo(vwf_twins)(t4)
    movz    t4, a1, t0            ; light text: the cell itself
    movz    t4, a1, t4            ; no twin: the cell itself
    lui     t3, hi(vwf_widths)
    addu    t3, t3, t4
    lbu     t0, lo(vwf_widths)(t3)
    andi    t0, t0, 0x7F
    bnez    t0, @@done
    nop
@@fixed:
    move    t0, s7
@@done:
    jr      ra
    nop

; vwf_advance: replaces "pen x += fixed advance" after a glyph is drawn.
; s0 = item (+8 = string), s2 = index of the cell just drawn, s7 = fixed
; advance. Must keep v1 and a0 (the routine still uses them).
vwf_advance:
    lw      t2, 8(s0)
    sll     t1, s2, 1
    addu    t2, t2, t1            ; t2 = the cell just drawn
    lhu     t0, 0(t2)
    move    t1, s7                ; its advance: the fixed one...
    sltiu   t3, t0, 0x800
    beqz    t3, @@have
    lbu     t3, 0x18(s0)          ; dark text advances by its plain twin
    lbu     t1, 0x19(s0)
    addu    t3, t3, t1
    lbu     t1, 0x1A(s0)
    addu    t3, t3, t1
    vwf_shadow t3, t1
    sltiu   t3, t3, DARK_SUM
    beqz    t3, @@ours
    sll     t1, t0, 1
    lui     t3, hi(vwf_twins)
    addu    t3, t3, t1
    lhu     t3, lo(vwf_twins)(t3)
    movn    t0, t3, t3
@@ours:
    move    t1, s7
    lui     t3, hi(vwf_widths)
    addu    t3, t3, t0
    lbu     t3, lo(vwf_widths)(t3)
    andi    t3, t3, 0x7F
    movn    t1, t3, t3            ; ...or ours
@@have:
    beqz    s2, @@add
    nop
    lhu     t3, -2(t2)            ; after a KEY marker the cell ends at a full fixed advance
    xori    t3, t3, KEY
    bnez    t3, @@add
    nop
    subu    t3, s7, t1
    sra     t3, t3, 1
    subu    t1, s7, t3
@@add:
    addu    v0, s4, t1
    jr      ra
    seh     s4, v0

    .align 4
vwf_widths:
    .incbin "build/font/widths.bin"   ; 2048 bytes, made by `boku4 font`
vwf_twins:
    .incbin "build/font/twins.bin"    ; 2048 u16: our cell -> its plain twin (0 = none), `boku4 font`
vwf_end:

.org MSG_SET_Y
    addiu   s2, zero, EN_Y
.org MSG_SET_X2
    addiu   s1, zero, EN_X
.org MSG_SET_X1
    addiu   s1, zero, EN_X
.org MSG_SET_GAPX
    addiu   v0, zero, EN_GAP        ; stored to [0x10] (extra advance)
.org MSG_STORE_GAPY
    sw      v0, 0x14(sp)            ; same gap as extra line pitch
.org MSG_STORE_VERT
    sw      zero, 0x1c(sp)          ; horizontal

.org HL_REMAP_CALL
    jal     vwf_pre
.org HL_ADVANCE
    jal     vwf_advance
    nop

.org vwf_end
