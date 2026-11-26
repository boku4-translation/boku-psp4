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

; Title tabs (S08 part 11). The green windows and their title tabs are drawn by code from lists of
; pieces in EBOOT data, 10 bytes each: s16 sprite id, x, y, w, h (-1 = the sprite's own size), ended
; by id -1. The tab was sized for the Japanese title, so "Fishing Gear" and "Settings" ran past its
; right side. Each tab grows to the right: its right corners and right edge move, its top and bottom
; edges widen, and the window's top edge (which starts where the tab ends) starts later by as much.
;
; Fishing gear (submenu_fish): list 0x08AA1D4C, drawn from index 0 by 0x088716E8 (called with index 0
; at 0x088746D4; the other calls start at 16, 28, 40 and 49, past this list's end at index 15).
; Text runs x 53-137 in the tab (inner edge x 47): 24 px more keeps the same 6 px margin.
FISH_TAB_D      equ 24
FISH_WIN_TOP    equ 0x08AA1D6A  ; index 3:  (12, 126, 33, 92, -1)  window top edge
FISH_TAB_TR     equ 0x08AA1D9C  ; index 8:  (8, 119, 18)           tab top-right corner
FISH_TAB_BR     equ 0x08AA1DB0  ; index 10: (10, 119, 44)          tab bottom-right corner
FISH_TAB_TOP    equ 0x08AA1DBA  ; index 11: (12, 47, 18, 72, -1)   tab top edge
FISH_TAB_BOT    equ 0x08AA1DC4  ; index 12: (12, 47, 47, 72, -1)   tab bottom edge
FISH_TAB_RIGHT  equ 0x08AA1DD8  ; index 14: (14, 122, 26, -1, 18)  tab right edge
; The dark translucent fill under the frame is a second list, 8 bytes each: s16 x, y, w, h, ended by
; x -1 (0x08AA1CAC, drawn from index 0 by 0x088714DC; other calls start at 4, 8, 12, 14). The tab's
; fill widens and the strip right of the tab starts later, so the two do not overlap (double alpha).
FISH_FILL_TAB   equ 0x08AA1CAC  ; (44, 22, 83, 26)
FISH_FILL_STRIP equ 0x08AA1CB4  ; (126, 36, 95, 13)
;
; Settings (submenu_config): edges and corners in one list at 0x08AA0A98, drawn by 0x08863378.
; Text runs x 53-113 (inner edge x 46): 20 px more keeps a 7 px margin.
CONF_TAB_D      equ 20
CONF_TAB_TOP    equ 0x08AA0A98  ; (7, 46, 15, 54, -1)    tab top edge
CONF_TAB_BOT    equ 0x08AA0AA2  ; (7, 46, 44, 54, -1)    tab bottom edge
CONF_WIN_TOP    equ 0x08AA0AAC  ; (7, 108, 30, 149, -1)  window top edge, to the corner at x 257
CONF_TAB_RIGHT  equ 0x08AA0ACA  ; (9, 103, 23, -1, 18)   tab right edge
CONF_TAB_TR     equ 0x08AA0AF2  ; (3, 100, 15, -1, -1)   tab top-right corner
CONF_TAB_BR     equ 0x08AA0B06  ; (5, 100, 41, -1, -1)   tab bottom-right corner
; Fill list (x, y, w, h) at 0x08AA0A58, drawn by 0x088631A8.
CONF_FILL_TAB   equ 0x08AA0A58  ; (40, 15, 64, 32)
CONF_FILL_STRIP equ 0x08AA0A60  ; (106, 30, 153, 19)

; Medals grid (submenu_medal): the nine labels are drawn by 0x089024D0 with x as an immediate at each
; call (columns x 32, 176, 320). The left column's cell runs x 26-167 and "Rubber-Monsters" ended on
; its divider; the column's three labels move 4 px left (3 px clear on both sides).
MEDAL_COL1_X    equ 28
MEDAL_COL1_A    equ 0x08889D90  ; addiu a3, zero, 0x20  (Picture Diary)
MEDAL_COL1_B    equ 0x08889E20  ; addiu a3, zero, 0x20  (Rubber-Monsters)
MEDAL_COL1_C    equ 0x08889EB0  ; addiu a3, zero, 0x20  (Empty Bottles)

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

; Each piece: x at +2, w at +6.
.org FISH_WIN_TOP + 2
    .halfword 126 + FISH_TAB_D
.org FISH_WIN_TOP + 6
    .halfword 92 - FISH_TAB_D
.org FISH_TAB_TR + 2
    .halfword 119 + FISH_TAB_D
.org FISH_TAB_BR + 2
    .halfword 119 + FISH_TAB_D
.org FISH_TAB_TOP + 6
    .halfword 72 + FISH_TAB_D
.org FISH_TAB_BOT + 6
    .halfword 72 + FISH_TAB_D
.org FISH_TAB_RIGHT + 2
    .halfword 122 + FISH_TAB_D
.org FISH_FILL_TAB + 4
    .halfword 83 + FISH_TAB_D
.org FISH_FILL_STRIP
    .halfword 126 + FISH_TAB_D
.org FISH_FILL_STRIP + 4
    .halfword 95 - FISH_TAB_D

.org CONF_TAB_TOP + 6
    .halfword 54 + CONF_TAB_D
.org CONF_TAB_BOT + 6
    .halfword 54 + CONF_TAB_D
.org CONF_WIN_TOP + 2
    .halfword 108 + CONF_TAB_D
.org CONF_WIN_TOP + 6
    .halfword 149 - CONF_TAB_D
.org CONF_TAB_RIGHT + 2
    .halfword 103 + CONF_TAB_D
.org CONF_TAB_TR + 2
    .halfword 100 + CONF_TAB_D
.org CONF_TAB_BR + 2
    .halfword 100 + CONF_TAB_D
.org CONF_FILL_TAB + 4
    .halfword 64 + CONF_TAB_D
.org CONF_FILL_STRIP
    .halfword 106 + CONF_TAB_D
.org CONF_FILL_STRIP + 4
    .halfword 153 - CONF_TAB_D

.org MEDAL_COL1_A
    addiu   a3, zero, MEDAL_COL1_X
.org MEDAL_COL1_B
    addiu   a3, zero, MEDAL_COL1_X
.org MEDAL_COL1_C
    addiu   a3, zero, MEDAL_COL1_X

.org menus_end
