; Places of button guides in menus (S12, textures/en/guides.toml): the English makes them wider, so they need
; room. Data tables in the EBOOT: s16 sprite, x, y per guide.

guides_end:

; food pantry, 0x08AA1154
.org 0x08AA1156 :: .halfword 235, 251     ; camera (was 263)

; Rubber-Monsters, 0x08AA0D00
.org 0x08AA0D08 :: .halfword 249, 251     ; camera (was 285)
.org 0x08AA0D14 :: .halfword 108, 251     ; poster (was 175)

; the win rate on the Rubber-Monster card: its English sits above the Japanese
.org 0x08866808 :: addiu t0, zero, 165      ; y (was 175)

; title menu: the hand (y 154 + 31 per row), 12 rows lower like the rows (textures/en/panels.toml)
.org 0x088AA120 :: addiu t0, t0, 166

.org guides_end
