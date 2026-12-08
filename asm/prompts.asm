; The last vertical prompts (S12): horizontal rows instead of vertical columns, as asm/shopmenu.asm.
;
; Four screens draw their rows with the vertical line wrapper 0x08902620 (a0 = layer, a1 = text, a2 = row,
; a3 = x, t0 = y): the first change of clothes (A16, KIGA 000-004), the drum dance (class CBonDance,
; B24201:004), the toothbrushing calendar's message (fn 0x33, A08000:002:00) and the password choice (fn 0x7E,
; C08000:135:03). The horizontal wrapper 0x089024D0 takes the same arguments. The pointing hand (0x088F9064,
; a3 = x, t0 = y) stood over its column, 32 px further left per option; it now sits left of its row, 18 px
; lower per option. Keys: down or left = next option, up or right = previous.

PR_HWRAP    equ 0x089024D0
PR_ROW      equ 18
PR_CUR_DX   equ HAND_R_DX   ; the right-pointing hand (hand_right in asm/choice.asm), tip just left of the row
PR_CUR_DY   equ 3

.macro pr_line, xa, ya, ja, x, y
    .org xa
    addiu   a3, zero, x
    .org ya
    addiu   t0, zero, y
    .org ja
    jal     PR_HWRAP
.endmacro

.macro pr_box, at, bx1, by1, bx2, by2
    .org at
    addiu   a0, zero, bx1
    addiu   a1, zero, by1
    addiu   a2, zero, bx2
    addiu   a3, zero, by2
.endmacro

; the hand: t0 = y + 18 * option (v1), computed in the three words that made the x
.macro pr_hand, xa, sa, sb, sc, ya, x, y
    .org xa
    addiu   a3, zero, x - PR_CUR_DX
    .org sa
    sll     t0, v1, 4
    .org sb
    sll     v1, v1, 1
    .org sc
    addu    t0, t0, v1
    .org ya
    addiu   t0, t0, y - PR_CUR_DY
.endmacro

prompts_end:

; change of clothes: two prompt rows, yes, no; the refusal
pr_box  0x0888ADBC, 112, 64, 368, 170
pr_line 0x0888ADF8, 0x0888ADFC, 0x0888AE08, 134, 74
pr_line 0x0888AE1C, 0x0888AE20, 0x0888AE2C, 134, 92
pr_line 0x0888AE40, 0x0888AE44, 0x0888AE50, 160, 118
pr_line 0x0888AE70, 0x0888AE78, 0x0888AE74, 160, 118 + PR_ROW
pr_hand 0x0888AE80, 0x0888AE88, 0x0888AE8C, 0x0888AE90, 0x0888AEA8, 160, 118
.org 0x0888AEA4 :: jal hand_right      ; was jal 0x088F9064
pr_box  0x0888AECC, 112, 104, 368, 146
pr_line 0x0888AF08, 0x0888AF0C, 0x0888AF18, 134, 114
; the clothes screen's title box (0x08901CC8 at 0x0888B330: x1 58, y1 17, x2, y2 45; the title KIGA:002:005 at
; x 70): 131 held the Japanese title, "Change clothes" ends near 176 (owner-spotted, S17), so the frame
; (textures/en/maps.toml, KIGA child 3) and this fill (x2 = 187) are 56 px wider
.org 0x0888B318 :: addiu a2, zero, 187
.org 0x0888B778 :: andi v0, v1, 0xC0
.org 0x0888B834 :: andi v0, v1, 0xC0
.org 0x0888B840 :: andi v0, v1, 0x30

; drum dance: start and stop (the second one shares the "no" row and the hand)
pr_box  0x0889A7A4, 148, 64, 330, 152    ; 148: room for the right-pointing hand (x 152)
pr_line 0x0889A7E0, 0x0889A7E4, 0x0889A7F0, 196, 74
pr_line 0x0889A804, 0x0889A808, 0x0889A814, 196, 100
pr_line 0x0889A834, 0x0889A83C, 0x0889A838, 196, 100 + PR_ROW
pr_hand 0x0889A844, 0x0889A84C, 0x0889A850, 0x0889A854, 0x0889A870, 196, 100
.org 0x0889A86C :: jal hand_right      ; was jal 0x088F9064
pr_box  0x0889A908, 156, 64, 330, 152
pr_line 0x0889A944, 0x0889A948, 0x0889A954, 196, 74
pr_line 0x0889A968, 0x0889A96C, 0x0889A978, 196, 100
.org 0x0889A2D4 :: andi v0, v1, 0x30
.org 0x0889A2E0 :: andi v0, v1, 0xC0

; toothbrushing calendar: one of rows 0-2, then row 3
pr_box  0x088275D0, 132, 104, 348, 164
.org 0x0882760C :: addiu a3, zero, 152
.org 0x08827610 :: addiu t0, zero, 114
pr_line 0x0882763C, 0x08827640, 0x08827650, 152, 114 + PR_ROW
pr_line 0x08827690, 0x08827694, 0x088276A4, 152, 114 + PR_ROW
.org 0x08827680 :: jal PR_HWRAP

; password choice: prompt and three answers
pr_box  0x088956E8, 64, 56, 408, 170     ; 64: room for the right-pointing hand (x 68)
pr_line 0x0889573C, 0x08895740, 0x0889574C, 112, 66
pr_line 0x088957B4, 0x088957B8, 0x088957C0, 112, 94
pr_line 0x088957D8, 0x088957DC, 0x088957E4, 112, 94 + PR_ROW
pr_line 0x088957FC, 0x08895800, 0x08895808, 112, 94 + 2 * PR_ROW
pr_hand 0x08895814, 0x0889581C, 0x08895820, 0x0889582C, 0x08895838, 112, 94
.org 0x08895848 :: j hand_right        ; was j 0x088F9064 (a tail call)
.org 0x0889599C :: andi v0, v1, 0xC0
.org 0x088959A4 :: andi v0, v1, 0x30

.org prompts_end
