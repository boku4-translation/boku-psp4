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
QX_OPT_X      equ 204            ; option rows, 49 px each
QX_OPT_Y      equ 100            ; below the question, so the hand (37 px tall) clears it
QX_ROW        equ 18
QX_CUR_DX     equ 23             ; hand sprite 24 x 37, tip near the bottom: just left of the row
QX_CUR_DY     equ 26             ; the hand bobs about 8 px; this centres the bob on the row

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
