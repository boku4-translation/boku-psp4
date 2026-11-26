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

menus_end:

.org ITEM_DESC_PITCH
    addiu   v0, zero, DESC_GAP
.org ITEM_DESC_Y
    addiu   t0, zero, DESC_Y
.org FISH_DESC_PITCH
    addiu   v0, zero, DESC_GAP
.org FISH_DESC_Y
    addiu   t0, zero, DESC_Y

.org menus_end
