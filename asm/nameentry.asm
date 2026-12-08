; Name entry (S08, D-007.3): the save title's text for each name key.
;
; The name is stored as key indices; the save dialogs turn it into the save title through a pointer per
; index (200 at 0x08AC0658) into small UTF-8 slots from 0x08AB2434 to 0x08AB272C (several indices share
; a blank slot). Our text for each slot, NUL-padded to the slot's room, is translation data: Python writes
; it after the code record (src/boku4/tldata.py, translation.name_slots; docs/payload-format.md).
;
; The name's glyphs (S17). Name entry also keeps the class and name as five glyph cells at game state +0x20
; (the in-game save and load lists draw them, research/surfaces.md "Name entry"). `0x08A62280` makes them from
; the key indices with `0x088864CC`, which reads each key's cell out of the keyboard rows: item = 2 * line - 4
; + column / 5 (the class rows by line), cell = column % 5, through the item walker `0x088864A8`, which ends an
; item at any word >= 0x8000. Our rows put a KEY marker (0x8080, asm/vwf.asm `vwf_key`) before each key, so
; the walker counted every marker as an item end and the cell read took the marker or the wrong key ("A" came
; out as "2"). Both now skip KEY markers. `0x088864A8` has no other caller.

NE_KEY      equ 0x8080

; ne_item: a0 = list, a1 = item -> v0 = the item's first word. As 0x088864A8, but a KEY marker ends no item.
ne_item:
    beqz    a1, @@done
    nop
    lhu     v0, 0(a0)
    addiu   a0, a0, 2
    srl     t0, v0, 15              ; 1 for a word >= 0x8000
    xori    t1, v0, NE_KEY
    movz    t0, zero, t1            ; ... unless it is a KEY marker
    b       ne_item
    subu    a1, a1, t0
@@done:
    jr      ra
    move    v0, a0

; ne_cell: a0 = row, a1 = cell -> v0 = that cell, KEY markers skipped (a gap has no marker and is a cell).
ne_cell:
    lhu     v0, 0(a0)
    xori    t0, v0, NE_KEY
    beqz    t0, ne_cell
    addiu   a0, a0, 2
    bnez    a1, ne_cell
    addiu   a1, a1, -1
    jr      ra
    nop

; The in-game save and load list (S17). Each file's first row is drawn piece by piece at fixed x: the name at
; 0x5D (its glyphs, from the save record + 0x18), SAVE:003:014 at the name's end in 16 px cells (0x9D for any
; 4-key name), 015 (the month) at 0xED, the day number (0x0890217C) at the end of 015 in 16 px cells, 016 after
; it. In our font that left "AAAA     's MemoriesAugust" and the day under the diary cover. The pieces now
; follow each other by their drawn widths (`cage_namew`, asm/sumo.asm), with a space before the month and the day
; ("AAAA's Memories August 1"; the PSP's own save title is "1) AAAA's Memories, August 1", EBOT:000).
; Function 0x0889DB18 (s2 = the screen, s6 = the file's record offset, s3 = the layer).
SV_NAME_X   equ 0x5D
SV_SPACE    equ 0x771               ; our space cell (font/charmap.tsv)

; sv_name_end -> v0 = x after the name; a1 = the screen's text list. Keeps a0.
sv_name_end:
    addiu   sp, sp, -8
    sw      ra, 0(sp)
    lw      v0, 0x14C(s2)
    lw      a1, 0x10(v0)
    addu    a1, s6, a1
    addiu   a1, a1, 0x18            ; the record's name glyphs, ended by 0x8001
    jal     cage_namew
    move    a2, zero
    addiu   v0, v0, SV_NAME_X
    lw      a1, 0x1C(s2)
    lw      ra, 0(sp)
    jr      ra
    addiu   sp, sp, 8

; sv_month_x -> a3 = x of the month (after 014 and a space); a1 = the text list. Keeps a0.
sv_month_x:
    addiu   sp, sp, -8
    sw      ra, 0(sp)
    jal     sv_name_end
    nop
    sw      v0, 4(sp)
    jal     cage_namew              ; a1 = the list
    addiu   a2, zero, 0xE
    lw      a3, 4(sp)
    addu    a3, a3, v0
    li      t0, vwf_widths + SV_SPACE
    lbu     t0, 0(t0)
    andi    t0, t0, 0x7F
    addu    a3, a3, t0
    lw      a1, 0x1C(s2)
    lw      ra, 0(sp)
    jr      ra
    addiu   sp, sp, 8

; sv_day_x -> a2 = x of the day number (after the month and a space); v1 = the screen's +0x14C. Keeps a0.
sv_day_x:
    addiu   sp, sp, -8
    sw      ra, 0(sp)
    jal     sv_month_x
    nop
    sw      a3, 4(sp)
    jal     cage_namew              ; a1 = the list
    addiu   a2, zero, 0xF
    lw      a2, 4(sp)
    addu    a2, a2, v0
    li      t0, vwf_widths + SV_SPACE
    lbu     t0, 0(t0)
    andi    t0, t0, 0x7F
    addu    a2, a2, t0
    lw      v1, 0x14C(s2)
    lw      ra, 0(sp)
    jr      ra
    addiu   sp, sp, 8

nameentry_end:

.org 0x088864A8 :: j ne_item :: nop
.org 0x088865D4 :: move a0, v0          ; name keys: cell a1 of row v0
.org 0x088865D8 :: jal ne_cell
.org 0x088865DC :: move a1, v1
.org 0x08886690 :: move a0, v0          ; class keys
.org 0x08886694 :: jal ne_cell
.org 0x08886698 :: move a1, s1

; the save list row (above)
.org 0x0889DC54
    jal     sv_name_end             ; 014 at the name's end
    move    a0, s3
    move    a3, v0
    addiu   a2, zero, 0xE
    move    t0, s4
    move    t1, s0
    addiu   t2, zero, 0x10
.org 0x0889DC78
    jal     sv_month_x              ; 015 after 014 and a space
    move    a0, s3
    addiu   a2, zero, 0xF
    nop
.org 0x0889DC9C
    jal     sv_day_x                ; the day right after 015
    nop

.org nameentry_end
