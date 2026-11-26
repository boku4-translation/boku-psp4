; Menu text boxes (S08): room for a third row in the description boxes.
;
; The item guide (submenu_item) and the fishing gear menu (submenu_fish) show a description in a
; box at the bottom, opened through 0x088E6314 with x 32, y 204 and an extra line pitch of 4
; (20 px rows): two rows fit, sized for the Japanese (26 cells a row). English needs a third row
; for about a third of these texts (research/renderer.md "Menu text"), so the rows move to a 14 px
; pitch from y 202, the pitch of the diary captions: three rows end inside the box's frame.
; The extra pitch is passed as a byte added to the 16 px cell, so -2 gives 14.

ITEM_DESC_PITCH equ 0x0886E078  ; addiu v0, zero, 4      (stored to the extra line pitch argument)
ITEM_DESC_Y     equ 0x0886E09C  ; addiu t0, zero, 0xCC   (y 204)
FISH_DESC_PITCH equ 0x088740A0  ; addiu v0, zero, 4
FISH_DESC_Y     equ 0x088740BC  ; addiu t0, zero, 0xCC

DESC_GAP        equ -2          ; 16 - 2 = 14 px rows
DESC_Y          equ 202

; The Monster Erasers bio (submenu_eraser) draws at x 142, y 96 with an extra pitch of 2 (18 px rows):
; five rows of 8 Japanese cells (128 px) in the yellow pane (y 88-192). The bio is drawn dark, so in
; plain twins (asm/vwf.asm); English needs up to 6 rows at the pane's full width (136 px), so the rows
; start a little higher and left, 17 px apart.
MONK_BIO_PITCH  equ 0x08866CA0  ; addiu v0, zero, 2      (stored to the extra line pitch argument)
MONK_BIO_Y      equ 0x08866C90  ; addiu t0, zero, 0x60   (y 96)
MONK_BIO_X      equ 0x08866C8C  ; addiu a3, zero, 0x8E   (x 142)
MONK_GAP        equ 1           ; 16 + 1 = 17 px rows: the 6th row's descenders end at y 189
MONK_Y          equ 89          ; ascenders start 2 px into the cell (y 91)
MONK_X          equ 140         ; with max_px 136 the rows end at the pane's right edge (x 276)

menus_end:

.org ITEM_DESC_PITCH
    addiu   v0, zero, DESC_GAP
.org ITEM_DESC_Y
    addiu   t0, zero, DESC_Y
.org FISH_DESC_PITCH
    addiu   v0, zero, DESC_GAP
.org FISH_DESC_Y
    addiu   t0, zero, DESC_Y
.org MONK_BIO_PITCH
    addiu   v0, zero, MONK_GAP
.org MONK_BIO_Y
    addiu   t0, zero, MONK_Y
.org MONK_BIO_X
    addiu   a3, zero, MONK_X

.org menus_end
