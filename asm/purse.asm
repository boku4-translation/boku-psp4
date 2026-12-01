; The money in the desk purse's bubble (S12, D-026): the yen sign in front of the number instead of after it.
;
; 0x0885ED38 draws the bubble (texture sprite 12) and the number through 0x0885E6C8 (a1 = x of the last digit,
; a2 = y, t0 = the amount; nothing from 10000 up), which has no other caller. The digits are 10x16 cells of
; sprite 13, 10 px apart. The sign is cell 10 of the sheet (textures/en/bubbles.toml, desk-purse-sign); it is
; drawn one cell left of the first digit, with the texture state the digits use. The number ends 12 px further
; right, where the sign after it was.

PU_VERTS    equ 0x088F067C      ; a0 = prim (6 = sprite), a1 = count, a2 = 0 -> vertices: s16 u, v, x, y, z

pu_sign:                        ; s1 = amount, fp = x of the last digit, s2 = y, s4 = the sheet's sprite (u, v)
    addiu   a0, zero, 6
    addiu   a1, zero, 1
    jal     PU_VERTS
    move    a2, zero
    slti    t1, s1, 10          ; one step left per digit, so one past the first
    addiu   t0, fp, -10
    bnez    t1, @@draw
    slti    t1, s1, 100
    addiu   t0, t0, -10
    bnez    t1, @@draw
    slti    t1, s1, 1000
    addiu   t0, t0, -10
    bnez    t1, @@draw
    nop
    addiu   t0, t0, -10
@@draw:
    lhu     t2, 0(s4)
    lhu     t3, 2(s4)
    addiu   t2, t2, 100
    sh      t2, 0(v0)
    sh      t3, 2(v0)
    sh      t0, 4(v0)
    sh      s2, 6(v0)
    sh      zero, 8(v0)
    addiu   t2, t2, 10
    addiu   t3, t3, 16
    addiu   t0, t0, 10
    addiu   t1, s2, 16
    sh      t2, 10(v0)
    sh      t3, 12(v0)
    sh      t0, 14(v0)
    sh      t1, 16(v0)
    sh      zero, 18(v0)
    slti    v0, s1, 1000        ; the two words the hook replaced
    beqz    v0, @@four
    slti    v0, s1, 100
    j       0x0885E7B0
    nop
@@four:
    j       0x0885EC08
    nop

purse_end:

.org 0x0885E7A4 :: j pu_sign :: nop
.org 0x0885ED94 :: addiu a1, zero, 317      ; x of the last digit (was 305)

.org purse_end
