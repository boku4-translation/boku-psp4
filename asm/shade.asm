; Dialogue shade (S06): the dark band behind the dialogue, turned horizontal.
;
; The dialogue system's shade object is drawn by 0x088E4928 (research/renderer.md): if the
; object is on (+0x22) it jumps to the style's method: +0x21 = 1 -> 0x088E42E8, a band at
; the right edge (where vertical Japanese starts), = 2 -> 0x088E40F0, the same at the left
; edge. Each is a sprite in the object's colour plus a 24 px soft edge (two triangles,
; alpha 1 -> full). English rows run along the bottom, so both styles jump to our method,
; which draws the same colour as a full-width band behind the rows, soft edge on top. The
; game still decides when (and whether) the shade is drawn.

SHADE_JUMP1    equ 0x088E4950   ; j 0x088E42E8 (style 1, right edge)
SHADE_JUMP2    equ 0x088E4958   ; j 0x088E40F0 (style 2, left edge)
SHADE_BEGIN    equ 0x088F46D4   ; set up the GE context (a0 = obj+4, a1 = a2 = 0, f12 = 0)
SHADE_STATE1   equ 0x088F54AC
SHADE_STATE2   equ 0x088F6344
SHADE_COLOUR   equ 0x088F56F8   ; a0..a3 = r, g, b, a: the colour of untextured prims
SHADE_POS      equ 0x088F0364   ; a0 = prim, a1 = count, a2 = 0 -> vertices: s16 x, y, z
SHADE_COLPOS   equ 0x088F04F0   ; same, vertices: u32 colour, s16 x, y, z (12 bytes)
SHADE_END      equ 0x088F4680   ; tail call that closes the draw

BAND_TOP       equ 188          ; solid from here to the screen bottom (rows start at y 196)
BAND_FADE      equ 20           ; soft edge above it

vwf_shade:
    addiu   sp, sp, -0x20
    sw      ra, 0x14(sp)
    sw      s4, 0x10(sp)
    sw      s3, 0x0c(sp)
    sw      s2, 0x08(sp)
    sw      s1, 0x04(sp)
    sw      s0, 0x00(sp)
    move    s0, a0
    mtc1    zero, f12
    move    a1, zero
    move    a2, zero
    jal     SHADE_BEGIN
    lw      a0, 4(s0)
    jal     SHADE_STATE1
    nop
    jal     SHADE_STATE2
    nop
    lbu     a0, 8(s0)
    lbu     a1, 9(s0)
    lbu     a2, 0xa(s0)
    jal     SHADE_COLOUR
    lbu     a3, 0xb(s0)
    ; s4 = the colour (ABGR as the GE takes it), s3 = the same with alpha 1
    lbu     t0, 8(s0)
    lbu     t1, 9(s0)
    lbu     t2, 0xa(s0)
    lbu     t3, 0xb(s0)
    sll     t1, t1, 8
    sll     t2, t2, 16
    or      t0, t0, t1
    or      t0, t0, t2
    sll     t3, t3, 24
    or      s4, t0, t3
    lui     t1, 0x100
    or      s3, t0, t1
    ; the band: one sprite (0, BAND_TOP) - (480, 272)
    addiu   a0, zero, 6
    addiu   a1, zero, 1
    jal     SHADE_POS
    move    a2, zero
    beqz    v0, @@done
    addiu   t0, zero, BAND_TOP
    sh      zero, 0(v0)
    sh      t0, 2(v0)
    sh      zero, 4(v0)
    addiu   t0, zero, 480
    sh      t0, 6(v0)
    addiu   t0, zero, 272
    sh      t0, 8(v0)
    sh      zero, 10(v0)
    ; the soft edge: (0,F)-(480,F)-(0,T) and (480,F)-(0,T)-(480,T), F = faint row, T = BAND_TOP
    addiu   s1, zero, BAND_TOP - BAND_FADE
    addiu   s2, zero, BAND_TOP
    addiu   a0, zero, 3
    addiu   a1, zero, 1
    jal     SHADE_COLPOS
    move    a2, zero
    beqz    v0, @@done
    nop
    move    a0, v0
    move    a1, s3
    move    a2, zero
    jal     @@vertex
    move    a3, s1
    move    a1, s3
    addiu   a2, zero, 480
    jal     @@vertex
    move    a3, s1
    move    a1, s4
    move    a2, zero
    jal     @@vertex
    move    a3, s2
    addiu   a0, zero, 3
    addiu   a1, zero, 1
    jal     SHADE_COLPOS
    move    a2, zero
    beqz    v0, @@done
    nop
    move    a0, v0
    move    a1, s3
    addiu   a2, zero, 480
    jal     @@vertex
    move    a3, s1
    move    a1, s4
    move    a2, zero
    jal     @@vertex
    move    a3, s2
    move    a1, s4
    addiu   a2, zero, 480
    jal     @@vertex
    move    a3, s2
@@done:
    ; lw ra/s4/s3/s2/s1/s0 from 0x14..0(sp), j SHADE_END, addiu sp, sp, 0x20: word for word the game's
    ; own epilogue at 0x08846200 (same frame, same tail call), so it is a copy op, not our bytes (S15 payload audit)
    copyorig 0x08846200, 0x20

; one 12-byte vertex at a0: colour a1, x a2, y a3, z 0; returns a0 + 12
@@vertex:
    sw      a1, 0(a0)
    sh      a2, 4(a0)
    sh      a3, 6(a0)
    sh      zero, 8(a0)
    jr      ra
    addiu   a0, a0, 12

vwf_shade_end:

.org SHADE_JUMP1
    j       vwf_shade
.org SHADE_JUMP2
    j       vwf_shade

.org vwf_shade_end
