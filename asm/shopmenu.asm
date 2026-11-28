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

SH_X1         equ 156            ; box
SH_X2         equ 330
SH_Y1         equ 64
SH_Y2         equ 166
SH_OPT_X      equ 196            ; option rows; the prompt (118 px) too, so the hand stays in the margin
SH_OPT_Y      equ 100
SH_PROMPT_X   equ SH_OPT_X
SH_PROMPT_Y   equ 74
SH_ROW        equ 18
SH_CUR_DX     equ 23             ; hand sprite 24 x 37, tip near the bottom: just left of the row
SH_CUR_DY     equ 34             ; measured in PPSSPP: the tip at the row's lower half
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
.org 0x0888C460
    addiu   t0, t0, SH_OPT_Y - SH_CUR_DY   ; delay slot of the hand's jal

; keys (a0 = buttons pressed this frame)
.org 0x0888D930
    andi    v0, a0, 0xC0        ; down or left: next option
.org 0x0888D938
    andi    v0, a0, 0x30        ; up or right: previous option

.org shopmenu_end
