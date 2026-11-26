; Choice lists (S08): horizontal rows instead of vertical columns.
;
; A choice (script op 0x24, research/event-bytecode.md "Choices") draws its text through one of five
; builders (0x088DD6E4, 0x088DD9D0, 0x088DDADC, 0x088DDC60, 0x088DDE94): no prompt (the whole text as
; one item), one prompt row (row 0 through 0x088E6A8C, one column right of the options item), or three
; prompt rows (rows 0-2, three columns), then the options item (the remaining rows, through 0x088E6314).
; All items are vertical, inside a box and with a pointing-hand cursor placed from the preset table at
; 0x08AC1984 (20 bytes per preset: s16 box x, y, w, h, text x, text y, extra advance, extra pitch;
; u8 option count, default, cursor column offset, cursor indent).
; English swaps the axes: every item horizontal at the options item's x, the prompt rows above the
; option rows, the cursor stepping down the rows (row = cursor + the preset's column offset) and
; sitting left of the row. The presets get English boxes: wide, one row per text row, above the
; dialogue band.

; (builder, what the word was) for each patched word
CH_E_PROMPT_X  equ 0x088DD774   ; addiu t0, s1, 0x24   prompt item x: one column right
CH_E_PROMPT_Y  equ 0x088DD77C   ; move t1, s2          prompt item y
CH_E_PROMPT_V  equ 0x088DD7BC   ; sw s5, 0x20(sp)      prompt item vertical
CH_E_OPT_V     equ 0x088DD814   ; sw s5, 0x1c(sp)      options item vertical
CH_A_ALL_V     equ 0x088DDA8C   ; sw t5, 0x1c(sp)      the one item (no prompt) vertical
CH_B_PROMPT_X  equ 0x088DDB6C   ; addiu t0, s1, 0x25
CH_B_PROMPT_Y  equ 0x088DDB74   ; move t1, s2
CH_B_PROMPT_V  equ 0x088DDBB4   ; sw s5, 0x20(sp)
CH_B_OPT_V     equ 0x088DDC0C   ; sw s5, 0x1c(sp)
CH_C_P0_X      equ 0x088DDCF0   ; addiu t0, s2, 0x50   (three prompt rows: x = s2, y = s3)
CH_C_P0_Y      equ 0x088DDD04   ; move t1, s3
CH_C_P0_V      equ 0x088DDD38   ; sw s5, 0x20(sp)
CH_C_P1_X      equ 0x088DDD4C   ; addiu t0, s2, 0x3e
CH_C_P1_Y      equ 0x088DDD5C   ; move t1, s3
CH_C_P1_V      equ 0x088DDD90   ; sw s5, 0x20(sp)
CH_C_P2_X      equ 0x088DDDA4   ; addiu t0, s2, 0x21
CH_C_P2_Y      equ 0x088DDDB0   ; move t1, s3
CH_C_P2_V      equ 0x088DDDE8   ; sw s5, 0x20(sp)
CH_C_OPT_V     equ 0x088DDE40   ; sw s5, 0x1c(sp)
CH_D_PROMPT_X  equ 0x088DDF24   ; addiu t0, s1, 0x25
CH_D_PROMPT_Y  equ 0x088DDF2C   ; move t1, s2
CH_D_PROMPT_V  equ 0x088DDF6C   ; sw s5, 0x20(sp)
CH_D_OPT_V     equ 0x088DDFC4   ; sw s5, 0x1c(sp)
CH_KEY_BACK    equ 0x088DE208   ; andi v0, a1, 0x20     right: previous option (the columns run right to left)
CH_KEY_NEXT    equ 0x088DE248   ; andi v0, a1, 0x80     left: next option
CH_CURSOR      equ 0x088DD648   ; lw v0, 0x50(a0)      cursor place; the next word is move v1, a0
CH_CURSOR_TAIL equ 0x088DD6BC   ; the cursor draw, with a3 = x and LO = y
CH_PRESETS     equ 0x08AC1984

CH_PITCH       equ 2            ; extra advance and extra line pitch: rows of 16 + 2, like the dialogue
CH_ROW         equ 16 + CH_PITCH
CH_BOX_X       equ 80
CH_BOX_W       equ 320
CH_TEXT_X      equ CH_BOX_X + 32   ; room for the hand left of the rows
CH_BOX_BOTTOM  equ 180          ; above the dialogue band (y 188 on)
CH_PAD         equ 12           ; box edge to the first row's top, and the last row's bottom
CH_CUR_DX      equ 23           ; hand sprite: 24 x 37, tip near the bottom; tip just left of the row
CH_CUR_DY      equ 30
CH_Y_FIX       equ 5            ; measured in PPSSPP: rows draw 5 px lower than the y given (cap tops 9 px below)
; a prompt row (0x088E6A8C) draws 4 px lower again than an options row; in the three-prompt builder
; rows 0 and 1 another 4 and 2 px (measured in PPSSPP)
CH_PROMPT_FIX  equ 4

choice_cursor:                  ; v1 = choice object (the delay slot of the hook)
    lw      v0, 0x50(v1)        ; preset
    lhu     a3, 8(v0)           ; text x
    lhu     t1, 0x54(v1)
    lw      t2, 0x58(v1)
    addu    a3, a3, t1
    addu    a3, a3, t2
    addiu   a3, a3, -CH_CUR_DX
    lhu     t0, 0xA(v0)         ; text y (the options item's first row)
    lhu     t1, 0x56(v1)
    lw      t2, 0x5C(v1)
    addu    t0, t0, t1
    addu    t0, t0, t2
    lb      t1, 0x1C(v1)        ; cursor
    lb      t2, 0x12(v0)        ; + the preset's column offset = the row in the options item
    addu    t1, t1, t2
    lh      t2, 0xE(v0)
    addiu   t2, t2, 16          ; row pitch
    mult    t1, t2
    mflo    t1
    addu    t0, t0, t1
    addiu   t0, t0, -CH_CUR_DY
    j       CH_CURSOR_TAIL
    mtlo    t0

; a preset: p = prompt rows (0, 1 or 3: which builder runs), o = rows of the options item; the box
; holds p + o rows and is bottom-aligned; text y is the options item's first row
.macro ch_preset, k, p, o
    .org CH_PRESETS + 20 * k
    .halfword CH_BOX_X, CH_BOX_BOTTOM - (2 * CH_PAD + (p + o) * CH_ROW - CH_PITCH)
    .halfword CH_BOX_W, 2 * CH_PAD + (p + o) * CH_ROW - CH_PITCH
    .halfword CH_TEXT_X, CH_BOX_BOTTOM - CH_PAD - o * CH_ROW + CH_PITCH - CH_Y_FIX
    .halfword CH_PITCH, CH_PITCH
.endmacro

choice_end:

.org CH_CURSOR
    j       choice_cursor
.org CH_KEY_BACK
    andi    v0, a1, 0x30        ; up or right
.org CH_KEY_NEXT
    andi    v0, a1, 0xC0        ; down or left
.org CH_E_PROMPT_X
    addiu   t0, s1, 0
.org CH_E_PROMPT_Y
    addiu   t1, s2, -CH_ROW - CH_PROMPT_FIX
.org CH_B_PROMPT_X
    addiu   t0, s1, 0
.org CH_B_PROMPT_Y
    addiu   t1, s2, -CH_ROW - CH_PROMPT_FIX
.org CH_D_PROMPT_X
    addiu   t0, s1, 0
.org CH_D_PROMPT_Y
    addiu   t1, s2, -CH_ROW - CH_PROMPT_FIX
.org CH_C_P0_X
    addiu   t0, s2, 0
.org CH_C_P0_Y
    addiu   t1, s3, -3 * CH_ROW - CH_PROMPT_FIX - 4
.org CH_C_P1_X
    addiu   t0, s2, 0
.org CH_C_P1_Y
    addiu   t1, s3, -2 * CH_ROW - CH_PROMPT_FIX - 2
.org CH_C_P2_X
    addiu   t0, s2, 0
.org CH_C_P2_Y
    addiu   t1, s3, -CH_ROW - CH_PROMPT_FIX
.org CH_E_PROMPT_V
    sw      zero, 0x20(sp)
.org CH_B_PROMPT_V
    sw      zero, 0x20(sp)
.org CH_D_PROMPT_V
    sw      zero, 0x20(sp)
.org CH_C_P0_V
    sw      zero, 0x20(sp)
.org CH_C_P1_V
    sw      zero, 0x20(sp)
.org CH_C_P2_V
    sw      zero, 0x20(sp)
.org CH_E_OPT_V
    sw      zero, 0x1c(sp)
.org CH_B_OPT_V
    sw      zero, 0x1c(sp)
.org CH_C_OPT_V
    sw      zero, 0x1c(sp)
.org CH_D_OPT_V
    sw      zero, 0x1c(sp)
.org CH_A_ALL_V
    sw      zero, 0x1c(sp)

; per preset: prompt rows and option rows, from the map choices (work/text/choices.tsv: rows - option
; count = prompt rows; seen in PPSSPP: preset 15 runs the one-prompt builder, 16 the three-prompt one).
; Presets no map text uses (1, 2, 9, 11, 12) get one prompt row.
ch_preset 0, 0, 2
ch_preset 1, 1, 2
ch_preset 2, 1, 2
ch_preset 9, 1, 2
ch_preset 10, 0, 2
ch_preset 11, 1, 2
ch_preset 12, 1, 3
ch_preset 13, 0, 3
ch_preset 14, 0, 3
ch_preset 15, 1, 2
ch_preset 16, 3, 2
ch_preset 17, 1, 3
ch_preset 18, 1, 2
ch_preset 19, 1, 2
ch_preset 20, 1, 2

.org choice_end
