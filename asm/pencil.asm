; The second text colour is pencil grey (S13, D-030): the diary's drawing captions ("{color}..." lines) read
; as the words in the picture, apart from Boku's red caption above them.
;
; In the horizontal layout routine 0x088E33A8, after a 0x8008 cell every glyph sprite takes its colour from the
; text system's +0x24..+0x27 instead of the item's +0x18 (research/renderer.md). The game leaves that colour at
; pure red and no game text uses 0x8008 (no row has a {color} tag), so the eight words that copy it now write
; our grey. The vertical routine is unchanged. a0 = the sprite; v0 and v1 are free here (the next word loads v1).

PENCIL_GREY equ 0x60            ; R = G = B, the day headers' pencil grey (textures/en/diary.toml)

pencil_end:

.org 0x088E356C
    addiu   v0, zero, PENCIL_GREY
    sb      v0, 0x18(a0)
    sb      v0, 0x19(a0)
    sb      v0, 0x1A(a0)
    addiu   v1, zero, 0xFF
    sb      v1, 0x1B(a0)
    nop
    nop

.org pencil_end
