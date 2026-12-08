; The shop's "What will you do?" choice (S11 part 3): horizontal rows instead of vertical columns.
;
; The shop (Yoshida's, and the same menu in B06 and C05: the map's child 10 list, SHOP in
; research/surfaces.md "Map menu lists") opens with a choice drawn by its own code, not by script op
; 0x24 (asm/choice.asm): at 0x0888C360 a box (0x08901CC8: x1, y1, x2, y2 = 164, 12, 315, 251), then
; four lines through the vertical line wrapper 0x08902620 (a2 = list item 0, 1, 2 and 34; a3 = x,
; t0 = y): columns right to left at x 282, 245, 214, 183. The horizontal wrapper 0x089024D0 takes the
; same arguments (x in a3, y in t0), so each call is pointed there. The pointing hand
; (0x088F9064, a3 = x, t0 = y) sat over its column at x 0xEC - 32 * option, y 25; the option is the
; shop object's +0x94 (0-2). Keys (0x0888D930): left (0x80) = next option, right (0x20) = previous.
;
; English: the prompt row, then the three option rows under it, all indented for the hand, which
; sits left of its row (as in asm/choice.asm); down or left = next, up or right = previous.

SH_X1         equ 148            ; box (the right-pointing hand starts at x 152)
SH_X2         equ 330
SH_Y1         equ 64
SH_Y2         equ 166
SH_OPT_X      equ 196            ; option rows; the prompt (118 px) too, so the hand stays in the margin
SH_OPT_Y      equ 100
SH_PROMPT_X   equ SH_OPT_X
SH_PROMPT_Y   equ 74
SH_ROW        equ 18
SH_CUR_DX     equ HAND_R_DX      ; the right-pointing hand (hand_right in asm/choice.asm), tip just left of the row
SH_CUR_DY     equ 3
SH_HWRAP      equ 0x089024D0     ; the horizontal line wrapper

.macro sh_line, xa, ya, ja, x, y
    .org xa
    addiu   a3, zero, x
    .org ya
    addiu   t0, zero, y
    .org ja
    jal     SH_HWRAP
.endmacro

shopmenu_end:

.org 0x0888C370
    addiu   a0, zero, SH_X1
    addiu   a1, zero, SH_Y1
    addiu   a2, zero, SH_X2
    addiu   a3, zero, SH_Y2

sh_line 0x0888C3AC, 0x0888C3B0, 0x0888C3BC, SH_PROMPT_X, SH_PROMPT_Y
sh_line 0x0888C3D0, 0x0888C3D4, 0x0888C3E0, SH_OPT_X, SH_OPT_Y
sh_line 0x0888C3F4, 0x0888C3F8, 0x0888C404, SH_OPT_X, SH_OPT_Y + SH_ROW
sh_line 0x0888C424, 0x0888C42C, 0x0888C428, SH_OPT_X, SH_OPT_Y + 2 * SH_ROW   ; y in the jal's delay slot

; the hand: x fixed, y = SH_OPT_Y - SH_CUR_DY + 18 * option (v1 = option from 0x0888C430)
.org 0x0888C434
    addiu   a3, zero, SH_OPT_X - SH_CUR_DX
.org 0x0888C43C
    sll     t0, v1, 4
    sll     v1, v1, 1
    addu    t0, t0, v1
.org 0x0888C45C
    jal     hand_right          ; was jal 0x088F9064
    addiu   t0, t0, SH_OPT_Y - SH_CUR_DY   ; delay slot of the hand's jal

; buy screen (S17, the owner saw "yen" run past the frames): the money box and the price rows draw the digits
; through 0x0888C480 (a2 = x 0x10C) and SHOP:001:004 " yen" (list item 4) at x 0x117. The English is about 25 px
; against the one 16 px cell of the Japanese, so both move 9 px left. The bottle screen's yen (x 0x10F / 0x17E,
; 0x10E) is unseen and unchanged.
SH_YEN_DX     equ 9
.org 0x0888D208 :: addiu a3, zero, 0x117 - SH_YEN_DX   ; money box: " yen"
.org 0x0888D288 :: addiu a2, zero, 0x10C - SH_YEN_DX   ; money box: the digits
.org 0x0888D3AC :: addiu a3, zero, 0x117 - SH_YEN_DX   ; price rows: " yen"
.org 0x0888D3D4 :: addiu a2, zero, 0x10C - SH_YEN_DX   ; price rows: the digits

; keys (a0 = buttons pressed this frame)
.org 0x0888D930
    andi    v0, a0, 0xC0        ; down or left: next option
.org 0x0888D938
    andi    v0, a0, 0x30        ; up or right: previous option

.org shopmenu_end
