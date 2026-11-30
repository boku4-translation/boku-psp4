; Sprite places in menus (S12; textures/en/guides.toml, panels.toml).

guides_end:

; the win rate on the Rubber-Monster card: its English sits above the Japanese
.org 0x08866808 :: addiu t0, zero, 165      ; y (was 175)

; title menu: the hand (y 154 + 31 per row), 12 rows lower like the rows (textures/en/panels.toml)
.org 0x088AA120 :: addiu t0, t0, 166

.org guides_end
