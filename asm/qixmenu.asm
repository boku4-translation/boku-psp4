; The 50-yen game's coin picker (S08 part 12): horizontal rows instead of vertical columns.
;
; Yoshida's 50-yen game (B05000 event 59) asks how many coins to use with system function 0x74,
; a picker object (0x0885D530, research/surfaces.md "qix") that draws subgame/qix_manual.bin child 2
; (QIXM: two question lines, then "0 coins" .. "5 coins") every frame through the line-picking
; 0x088E6904, one call per line with x and y as immediates (0x0885C9DC). Lines 2-7 are drawn twice
; over, once per colour (available / not affordable). The stacked argument at sp+0x20 is the
; vertical flag. Japanese: the question as two columns at x 286 and 266, the options as a grid of
; columns, right to left, x 233/209/185 at y 72 (0-2) and y 144 (3-5), in a box sprite at about
; x 172-315, y 24-214. The hand cursor's place comes from a switch on the picker's +0x20 (the
; option, 0-5) at 0x0885D044; the keys step the option left +1, right -1, down +3, up -3 (wrapping).
;
; English: every line horizontal, the question at the box's left, the options as one list of six
; rows indented for the hand, which sits left of its row (as in asm/choice.asm). Up and down step
; one option (the old left/right), left and right three (the old up/down).

QX_Q_X        equ 180            ; question rows: "coins will you use?" is 130 px, the box ends at 315
QX_Q_Y        equ 30
QX_OPT_X      equ 216            ; option rows, 49 px each; the hand (44 px left of them) starts at the box (x 172)
QX_OPT_Y      equ 100            ; below the question, so the hand (37 px tall) clears it
QX_ROW        equ 18
QX_CUR_DX     equ HAND_R_DX      ; the right-pointing hand (asm/choice.asm), tip just left of the row
QX_CUR_DY     equ (-5)           ; its tip on the row's middle (the down hand's was at 26 + 36 below)

; The right-pointing hand (S17). The picker draws its hand itself (0x0885D0A4 on): sprite 3 of its own atlas
; (picker +4: three 480 x 272 screens and the 24 x 40 down hand, no other hand), placed at the cursor x, y plus
; the hand object's bob (picker +0x34: +0x1C x, +0x20 y). The shared hand sheet is the resident system texture
; 6 (0x088054A8(6), as the shop's hand uses at 0x0888D62C), whose sprite 2 points right (asm/choice.asm).
; qx_hand_init builds our own atlas object over it at each picker start (the ctor 0x088F1E68 only fills the
; struct: no allocation, nothing to free); qx_hand_bind draws sprite 2 from it, or the picker's own sprite 3
; when texture 6 was not loaded (the atlas's +8 stays 0). The two bob loads are swapped so it bobs towards the
; text, by the same amount.
QX_RES        equ 0x088054A8     ; v0 = resident system texture a0, or 0
QX_ATLAS_NEW  equ 0x088F1E68     ; atlas ctor (a0 = atlas, a1 = texture)
QX_ATLAS_RST  equ 0x088F1C78     ; atlas reset (+8..+0x40 to 0)
QX_SPRITE     equ 0x088F1F50     ; v0 = sprite record (a0 = atlas, a1 = index)
QX_BIND       equ 0x088F5330     ; set the sprite record (a0 = atlas, a1 = record)
QX_TEXBIND    equ 0x088F61E8     ; bind the atlas's texture (a0 = atlas)
QX_HINIT_FN   equ 0x088F9020     ; the hand object init (equ names are case-blind: not QX_HAND_INIT)

.align 4
qx_atlas:
    .fill 0x44

qx_hand_init:                    ; replaces the jal to the hand object's init (0x0885D454); its arguments live
    addiu   sp, sp, -0x30
    sw      ra, 0(sp)
    sw      a0, 4(sp)
    sw      a2, 8(sp)
    sw      a3, 0xC(sp)
    sw      t0, 0x10(sp)
    sw      t1, 0x14(sp)
    sw      t2, 0x18(sp)
    sw      t3, 0x1C(sp)
    swc1    f12, 0x20(sp)
    swc1    f13, 0x24(sp)
    sw      a1, 0x28(sp)
    jal     QX_RES
    addiu   a0, zero, 6
    la      a0, qx_atlas
    beqz    v0, @@none
    nop
    jal     QX_ATLAS_NEW
    move    a1, v0
    b       @@args
    nop
@@none:
    jal     QX_ATLAS_RST
    nop
@@args:
    lw      ra, 0(sp)
    lw      a0, 4(sp)
    lw      a1, 0x28(sp)            ; the hand object keeps the picker's atlas (it only draws through us)
    lw      a2, 8(sp)
    lw      a3, 0xC(sp)
    lw      t0, 0x10(sp)
    lw      t1, 0x14(sp)
    lw      t2, 0x18(sp)
    lw      t3, 0x1C(sp)
    lwc1    f12, 0x20(sp)
    lwc1    f13, 0x24(sp)
    j       QX_HINIT_FN
    addiu   sp, sp, 0x30

qx_hand_bind:                    ; s3 = picker; does the old D100-D118: s2 = the sprite record, bound
    addiu   sp, sp, -0x10
    sw      ra, 0(sp)
    la      a0, qx_atlas
    lw      v0, 8(a0)
    bnez    v0, @@ours
    addiu   a1, zero, 2
    lw      a0, 4(s3)               ; texture 6 missing: the picker's own down hand
    addiu   a1, zero, 3
@@ours:
    sw      a0, 4(sp)
    jal     QX_TEXBIND              ; the picker bound its own atlas's texture at 0x0885D0E4: ours instead
    sw      a1, 8(sp)
    lw      a0, 4(sp)
    jal     QX_SPRITE
    lw      a1, 8(sp)
    move    s2, v0
    lw      a0, 4(sp)
    jal     QX_BIND
    move    a1, v0
    lw      ra, 0(sp)
    jr      ra
    addiu   sp, sp, 0x10

; (x word, y word, vertical-flag word) of one 0x088E6904 call: addiu t0 / addiu t1 / sw rX, 0x20(sp)
.macro qx_line, xa, ya, fa, x, y
    .org xa
    addiu   t0, zero, x
    .org ya
    addiu   t1, zero, y
    .org fa
    sw      zero, 0x20(sp)
.endmacro

; (x word, y word) of one cursor case: addiu v1 (x) / addiu a0 (y)
.macro qx_cursor, xa, ya, n
    .org xa
    addiu   v1, zero, QX_OPT_X - QX_CUR_DX
    .org ya
    addiu   a0, zero, QX_OPT_Y + n * QX_ROW - QX_CUR_DY
.endmacro

qixmenu_end:

qx_line 0x0885CA30, 0x0885CA34, 0x0885CA60, QX_Q_X, QX_Q_Y
qx_line 0x0885CA88, 0x0885CA8C, 0x0885CAB8, QX_Q_X, QX_Q_Y + QX_ROW
; available colour
qx_line 0x0885CAE8, 0x0885CAEC, 0x0885CB00, QX_OPT_X, QX_OPT_Y
qx_line 0x0885CB54, 0x0885CB58, 0x0885CB6C, QX_OPT_X, QX_OPT_Y + QX_ROW
qx_line 0x0885CBC0, 0x0885CBC4, 0x0885CBD8, QX_OPT_X, QX_OPT_Y + 2 * QX_ROW
qx_line 0x0885CC2C, 0x0885CC30, 0x0885CC44, QX_OPT_X, QX_OPT_Y + 3 * QX_ROW
qx_line 0x0885CC98, 0x0885CC9C, 0x0885CCB0, QX_OPT_X, QX_OPT_Y + 4 * QX_ROW
qx_line 0x0885CD04, 0x0885CD08, 0x0885CD1C, QX_OPT_X, QX_OPT_Y + 5 * QX_ROW
; not-affordable colour
qx_line 0x0885CD84, 0x0885CD88, 0x0885CDA0, QX_OPT_X, QX_OPT_Y
qx_line 0x0885CDF4, 0x0885CDF8, 0x0885CE10, QX_OPT_X, QX_OPT_Y + QX_ROW
qx_line 0x0885CE64, 0x0885CE68, 0x0885CE80, QX_OPT_X, QX_OPT_Y + 2 * QX_ROW
qx_line 0x0885CED4, 0x0885CED8, 0x0885CEF0, QX_OPT_X, QX_OPT_Y + 3 * QX_ROW
qx_line 0x0885CF44, 0x0885CF48, 0x0885CF60, QX_OPT_X, QX_OPT_Y + 4 * QX_ROW
qx_line 0x0885CFB4, 0x0885CFB8, 0x0885CFD0, QX_OPT_X, QX_OPT_Y + 5 * QX_ROW

qx_cursor 0x0885D0A4, 0x0885D0A8, 0   ; the switch's default case
qx_cursor 0x0885D248, 0x0885D250, 1   ; the y word sits in the j's delay slot
qx_cursor 0x0885D23C, 0x0885D244, 2
qx_cursor 0x0885D230, 0x0885D238, 3
qx_cursor 0x0885D224, 0x0885D22C, 4
qx_cursor 0x0885D218, 0x0885D220, 5

; the right-pointing hand (see qx_hand_init above)
.org 0x0885D454 :: jal qx_hand_init     ; was jal 0x088F9020; its delay slot (move t3, zero) stays
.org 0x0885D0BC :: lw s1, 0x1C(v0)      ; y + the horizontal bob (was +0x20)
.org 0x0885D0C0 :: lw s0, 0x20(v0)      ; x + the vertical bob (was +0x1C)
.org 0x0885D100
    jal     qx_hand_bind            ; was: the picker's atlas, sprite 3, bound; s2 = the record
    nop
    nop
    nop
    nop
    nop
    nop

; keys (a1 = buttons pressed this frame): the left test (+1) now reads down, right (-1) up,
; up (-3) left, down (+3) right
.org 0x0885DAB0
    andi    v0, a1, 0x40
.org 0x0885DAFC
    andi    v0, a1, 0x10
.org 0x0885DB04
    andi    v0, a1, 0x80
.org 0x0885DB0C
    andi    v0, a1, 0x20

.org qixmenu_end
