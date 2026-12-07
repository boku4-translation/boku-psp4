; Voice clip subtitles (S14 task 6, D-038): the English of a VOX clip drawn while it plays.
;
; Play: the game's sound manager plays a wave of a loaded bank by index through 0x08907894
; (a0 = manager, a1 = wave index, a2/a3 = volumes, t0 = slot; play-by-name 0x08907990 ends here
; too). The slot's bank is a sound-library id at manager +0x20 + 4 * slot (state at +0x34, loaded
; when >= 2); the library's bank objects are 0x1A8 bytes from *0x08ADECAC (valid when +0x0C bit 0
; is set), with the NAME chunk at +0x3C (entries of u32 type << 16 | index, u32 name pointer from
; +8, offset from the bank file at +0x14), its count at +0x40. We find the name of the played index, turn `DDDDDD_NN` into
; DDDDDD * 100 + NN and look it up in our table (the voice pack, `subtitles.vox_pack`,
; found through the tl_area header: docs/payload-format.md); a hit becomes the current line with the clip's length and the start time.
; Draw: the text task's frame loop (0x088E78F0) draws the text layers through 0x088E5454 once a
; frame; we hook that call and first add the current line through the game's line draw 0x088E6904
; (the menus' horizontal text: our VWF and the outlined look), centred, until the clip's length
; has passed. One line at a time: a newer clip replaces it.
; Research: research/surfaces.md "Voice" ("Play paths").

; VOX_PLAY: addiu sp, sp, -0x20 / sll v0, t0, 2
VOX_PLAY        equ 0x08907894
; VOX_FRAME: jal 0x088E5454 (the text layers' draw), lw a0, 0xC(s0) in the slot
VOX_FRAME       equ 0x088E7968
VOX_LAYERS      equ 0x088E5454
; VOX_LINE: text system, layer, cells, item, x, y, 0, 0xFF, stack args
VOX_LINE        equ 0x088E6904
VOX_TEXTSYS     equ 0x08ADC584
VOX_BANKS       equ 0x08ADECAC
VOX_TIME        equ 0x08A64EFC   ; sceKernelGetSystemTimeLow stub
VOX_LAYER       equ 0x10         ; the top layer: above the screen fades (0xD, the menus' line layer, is under them)
VOX_Y           equ 216          ; subtitles.VOX_Y

voxs_play:                           ; sp already lowered by the hook's delay slot
    addiu   sp, sp, -0x20
    sw      ra, 0x1C(sp)
    sw      a0, 0x00(sp)
    sw      a1, 0x04(sp)
    sw      a2, 0x08(sp)
    sw      a3, 0x0C(sp)
    jal     vox_find
    sw      t0, 0x10(sp)
    lw      a0, 0x00(sp)
    lw      a1, 0x04(sp)
    lw      a2, 0x08(sp)
    lw      a3, 0x0C(sp)
    lw      t0, 0x10(sp)
    lw      ra, 0x1C(sp)
    addiu   sp, sp, 0x20
    j       VOX_PLAY + 8
    sll     v0, t0, 2                ; the second instruction the hook replaced

; vox_find: a0 manager, a1 index, t0 slot -> sets vox_cur / vox_start on a table hit.
vox_find:
    sll     t1, t0, 2
    addu    t1, a0, t1
    lw      t2, 0x34(t1)
    slti    t2, t2, 2
    bnez    t2, @@out                ; slot not loaded: the game will not play
    lw      t2, 0x20(t1)
    bltz    t2, @@out
    nop
    li      t3, VOX_BANKS
    lw      t3, 0(t3)
    li      t4, 0x1A8
    mult    t2, t4
    mflo    t4
    addu    t3, t3, t4               ; bank object
    lw      t4, 0x0C(t3)
    andi    t4, t4, 1
    beqz    t4, @@out
    lw      t5, 0x3C(t3)
    beqz    t5, @@out
    lw      t6, 0x40(t3)
    addiu   t5, t5, 8
@@scan:
    blez    t6, @@out
    lhu     t7, 0(t5)
    bne     t7, a1, @@next
    lhu     t7, 2(t5)
    li      t8, 0x3000               ; a wave
    beq     t7, t8, @@name
    nop
@@next:
    addiu   t5, t5, 8
    b       @@scan
    addiu   t6, t6, -1
@@name:
    lw      t7, 4(t5)                ; "DDDDDD_NN", from the bank file's start
    lw      t2, 0x14(t3)
    addu    t7, t7, t2
    move    t8, zero
    li      t9, 9
@@digit:
    lbu     t2, 0(t7)
    addiu   t7, t7, 1
    addiu   t9, t9, -1
    li      t4, 2
    beq     t9, t4, @@under          ; the 7th character
    addiu   t2, t2, -0x30
    sltiu   t4, t2, 10
    beqz    t4, @@out
    sll     t4, t8, 3
    sll     t8, t8, 1
    addu    t8, t8, t4
    b       @@more
    addu    t8, t8, t2
@@under:
    li      t4, 0x5F - 0x30
    bne     t2, t4, @@out
@@more:
    nop
    bnez    t9, @@digit
    nop
    lbu     t2, 0(t7)
    bnez    t2, @@out                ; longer than 9
    nop
    la      t3, tl_area
    lw      t3, 4(t3)                ; the voice pack (tl_area header word 1; 0 = none)
    beqz    t3, @@out
    nop
    lw      t4, 0(t3)                ; count
    addiu   t5, t3, 4
@@look:
    blez    t4, @@out
    lw      t6, 0(t5)
    beq     t6, t8, @@hit
    addiu   t4, t4, -1
    b       @@look
    addiu   t5, t5, 16
@@hit:
    addiu   sp, sp, -0x10
    sw      ra, 0(sp)
    jal     VOX_TIME
    sw      t5, 4(sp)
    lw      t5, 4(sp)
    lw      ra, 0(sp)
    addiu   sp, sp, 0x10
    la      t3, vox_cur
    sw      t5, 0(t3)
    sw      v0, 4(t3)
@@out:
    jr      ra
    nop

; voxs_frame: the hooked call of the text layers' draw (a0 = its argument).
voxs_frame:
    addiu   sp, sp, -0x50
    sw      ra, 0x48(sp)
    sw      a0, 0x40(sp)
    sw      s0, 0x44(sp)
    la      t0, vox_cur
    lw      s0, 0(t0)
    beqz    s0, @@done
    nop
    jal     VOX_TIME
    nop
    la      t0, vox_cur
    lw      t1, 4(t0)
    subu    v0, v0, t1
    lw      t2, 4(s0)                ; the clip's length (us)
    sltu    t3, v0, t2
    bnez    t3, @@draw
    nop
    b       @@done
    sw      zero, 0(t0)
@@draw:
    li      v0, VOX_TEXTSYS
    lw      a0, 0(v0)
    beqz    a0, @@done
    nop
    li      a1, VOX_LAYER
    la      a2, tl_area
    lw      a2, 4(a2)
    lw      t0, 8(s0)
    addu    a2, a2, t0
    move    a3, zero
    lhu     t0, 12(s0)
    li      t1, VOX_Y
    move    t2, zero
    li      t3, 0xFF
    li      v0, 0xFF
    sw      v0, 0x00(sp)
    sw      v0, 0x04(sp)
    sw      v0, 0x08(sp)
    li      v0, 0x10
    sw      v0, 0x0C(sp)
    sw      v0, 0x10(sp)
    sw      zero, 0x14(sp)
    sw      zero, 0x18(sp)
    li      v0, 1
    sw      v0, 0x1C(sp)             ; shown
    sw      zero, 0x20(sp)           ; horizontal
    sw      zero, 0x24(sp)
    sw      zero, 0x28(sp)
    sw      zero, 0x2C(sp)
    jal     VOX_LINE
    sw      zero, 0x30(sp)
@@done:
    lw      a0, 0x40(sp)
    lw      s0, 0x44(sp)
    lw      ra, 0x48(sp)
    j       VOX_LAYERS
    addiu   sp, sp, 0x50

.align 4
vox_cur:
    .word 0, 0                       ; current record, start time (us)
vox_end:

.org VOX_PLAY
    j       voxs_play
    addiu   sp, sp, -0x20

.org VOX_FRAME
    jal     voxs_frame

.org vox_end
