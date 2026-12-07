; Movie subtitles (S14 task 5, D-037): English cues blended into each decoded movie frame.
;
; The movie player's video update (0x08928378) calls scePsmfPlayerGetVideoData (stub 0x08A6525C)
; with the player's video data at player+0x48 (frameWidth 512, displaybuf, displaypts); on success
; (v0 = 0, at 0x089283E8) it calls a virtual method and draws the frame buffer (VRAM, 32-bit
; ABGR, 512 px a row) as a texture. We hook that success path: before the game draws the frame,
; subs_draw blends every cue whose [start, end) holds displaypts (90 kHz) into the buffer.
; The movie is the player index in 0x08ADE3B4 (MovieProc; the table at 0x08AA6110 has 11 records).
; Cue data: the movie pack (subtitles.pack), found through the tl_area header (docs/payload-format.md):
; 11 x (u32 first cue, u32 count), two 16-entry palettes, 24-byte cue records, then RLE pixel streams
; (format in src/boku4/subtitles.py `rle`). With no pack (header word 0) the player is left alone.
; The buffer is the decoder's: each new frame overwrites it, so a frame is drawn on once (the pts
; of the last frame drawn is kept, so a repeated GetVideoData of the same frame is skipped).
; Research: research/surfaces.md "Movies".

SUBS_HOOK       equ 0x089283E8   ; lw v1, 0(s0) / lw v0, 0x28(v1) on GetVideoData success
SUBS_MOVIE_IDX  equ 0x08ADE3B4   ; MovieProc's movie index (record of the table 0x08AA6110)
SUBS_MOVIES     equ 11
SUBS_ROW_BYTES  equ 512 * 4      ; the frame buffer's row

subs_draw:
    addiu   sp, sp, -0x30
    sw      ra, 0x2c(sp)
    sw      s1, 0x10(sp)
    sw      s2, 0x14(sp)
    sw      s3, 0x18(sp)
    sw      s4, 0x1c(sp)
    sw      s5, 0x20(sp)
    sw      s6, 0x24(sp)
    sw      s7, 0x28(sp)
    li      t0, SUBS_MOVIE_IDX
    lw      t0, 0(t0)
    sltiu   t1, t0, SUBS_MOVIES
    beqz    t1, @@out
    lw      s3, 0x50(s0)            ; displaypts
    la      t1, subs_last
    lw      t2, 0(t1)
    lw      t3, 4(t1)
    lw      s4, 0x4C(s0)            ; displaybuf
    bne     t2, s3, @@fresh
    nop
    beq     t3, s4, @@out           ; this frame already has its cues
    nop
@@fresh:
    sw      s3, 0(t1)
    sw      s4, 4(t1)
    lui     t1, 0x4000
    or      s4, s4, t1              ; uncached
    la      s7, tl_area
    lw      s7, 0(s7)               ; the movie pack (tl_area header word 0; 0 = none)
    beqz    s7, @@out
    nop
    sll     t0, t0, 3
    addu    t0, s7, t0
    lw      s1, 0(t0)
    lw      s2, 4(t0)
    addu    s1, s7, s1              ; first cue record
@@cue:
    beqz    s2, @@out
    lw      t0, 0(s1)
    sltu    t2, s3, t0
    bnez    t2, @@next              ; before its start
    lw      t1, 4(s1)
    sltu    t2, s3, t1
    beqz    t2, @@next              ; at or past its end
    nop
    jal     subs_blit
    move    a0, s1
@@next:
    addiu   s2, s2, -1
    b       @@cue
    addiu   s1, s1, 24
@@out:
    lw      s1, 0x10(sp)
    lw      s2, 0x14(sp)
    lw      s3, 0x18(sp)
    lw      s4, 0x1c(sp)
    lw      s5, 0x20(sp)
    lw      s6, 0x24(sp)
    lw      s7, 0x28(sp)
    lw      ra, 0x2c(sp)
    addiu   sp, sp, 0x30
    lw      v1, 0(s0)               ; the two loads the hook replaced
    jr      ra
    lw      v0, 0x28(v1)

; subs_blit: a0 = cue record; s4 = frame buffer (uncached), s7 = subs_data. Clobbers t*, a*, v*, s5, s6.
subs_blit:
    lhu     t0, 8(a0)               ; x
    lhu     t1, 10(a0)              ; y
    lhu     s5, 12(a0)              ; w
    lhu     t2, 14(a0)              ; h
    lw      t3, 16(a0)
    addu    t3, s7, t3              ; pixel stream
    lw      t4, 20(a0)
    addu    t4, s7, t4              ; palette
    sll     t1, t1, 9
    addu    t1, t1, t0
    sll     t1, t1, 2
    addu    t5, s4, t1              ; pen
    mult    s5, t2
    mflo    t7                      ; pixels left
    move    t6, s5                  ; pixels left in this row
    li      s6, SUBS_ROW_BYTES
    sll     t0, s5, 2
    subu    s6, s6, t0              ; skip at a row end
@@byte:
    lbu     t8, 0(t3)
    addiu   t3, t3, 1
    andi    t0, t8, 0x80
    bnez    t0, @@ink
    andi    t9, t8, 15
    addiu   t8, t8, 1               ; 0x00-0x7F: b + 1 clear pixels
    b       @@run
    move    t9, zero
@@ink:
    ext     t8, t8, 4, 3
    addiu   t8, t8, 1               ; ((b >> 4) & 7) + 1 pixels of b & 15
@@run:
    sll     a0, t9, 3
    addu    a0, t4, a0
    lw      a1, 0(a0)               ; premultiplied colour
    lw      a2, 4(a0)               ; inverse alpha 0..256
@@pix:
    beqz    t9, @@adv
    lw      a3, 0(t5)
    ext     v0, a3, 0, 8            ; out = (dst * inv >> 8) + pre, per channel
    mult    v0, a2
    mflo    v0
    srl     v0, v0, 8
    ext     v1, a3, 8, 8
    mult    v1, a2
    mflo    v1
    srl     v1, v1, 8
    ins     v0, v1, 8, 8
    ext     v1, a3, 16, 8
    mult    v1, a2
    mflo    v1
    srl     v1, v1, 8
    ins     v0, v1, 16, 8
    addu    v0, v0, a1
    lui     v1, 0xFF00
    or      v0, v0, v1
    sw      v0, 0(t5)
@@adv:
    addiu   t5, t5, 4
    addiu   t6, t6, -1
    bnez    t6, @@left
    addiu   t7, t7, -1
    addu    t5, t5, s6
    move    t6, s5
@@left:
    beqz    t7, @@done
    addiu   t8, t8, -1
    bnez    t8, @@pix
    nop
    b       @@byte
    nop
@@done:
    jr      ra
    nop

.align 4
subs_last:
    .word 0xFFFFFFFF, 0
subs_end:

.org SUBS_HOOK
    jal     subs_draw
    nop

.org subs_end
