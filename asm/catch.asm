; The catch screen of a fishing spot and the fish and insect entries of the picture diary (S12): places for the
; English words, which are wider than the Japanese.

; Catch screen, drawn by 0x089B2710. Each text is an item of the map's fishing list at a fixed x; the numbers are
; sprites (0x089B0F6C, a3 = x; counts by digit). Row 1: name, size / count. Row 2: total, average, biggest.
CT_ROW1_NUM equ 270
CT_ROW1_SEP equ 366
CT_TOTAL    equ 16
CT_AVERAGE  equ 140
CT_BIGGEST  equ 306

; The time of day on a diary entry is one of five cells of a sheet (textures/en/bubbles.toml, diary-time).
DE_CELL     equ 78              ; cell width (was 32)
DE_SHIFT    equ 46              ; the size number and its unit stand this much further right

catch_end:

.org 0x089B28AC :: addiu a3, zero, CT_ROW1_NUM
.org 0x089B2858 :: addiu a3, zero, CT_ROW1_SEP
.org 0x089B3060 :: addiu a0, zero, CT_ROW1_SEP + 8      ; tens
.org 0x089B302C :: addiu a0, zero, CT_ROW1_SEP + 9      ; tens, shadow
.org 0x089B2A44 :: addiu a0, zero, CT_ROW1_SEP + 18     ; ones
.org 0x089B2A00 :: addiu a0, zero, CT_ROW1_SEP + 19     ; ones, shadow
.org 0x089B288C :: addiu a3, zero, CT_ROW1_SEP + 30     ; "caught"

.org 0x089B2830 :: addiu a3, zero, CT_TOTAL
.org 0x089B30C8 :: addiu a0, zero, CT_TOTAL + 41        ; tens
.org 0x089B3094 :: addiu a0, zero, CT_TOTAL + 42        ; tens, shadow
.org 0x089B2988 :: addiu a0, zero, CT_TOTAL + 51        ; ones
.org 0x089B2944 :: addiu a0, zero, CT_TOTAL + 52        ; ones, shadow
.org 0x089B27C4 :: addiu a3, zero, CT_TOTAL + 63        ; "caught"
.org 0x089B27E8 :: addiu a3, zero, CT_AVERAGE
.org 0x089B28C8 :: addiu a3, zero, CT_AVERAGE + 58      ; its number, after a colon
.org 0x089B280C :: addiu a3, zero, CT_BIGGEST
.org 0x089B28E4 :: addiu a3, zero, CT_BIGGEST + 56

; diary: u of the time cell by hour, and its width (screen and texture)
.org 0x0887CB44 :: addiu s5, zero, DE_CELL
.org 0x0887CB58 :: addiu s5, zero, DE_CELL * 2
.org 0x0887C968 :: addiu s5, zero, DE_CELL * 3
.org 0x0887C97C :: addiu s5, zero, DE_CELL * 4
.org 0x0887CA28 :: addiu t0, t0, DE_CELL
.org 0x0887CAC0 :: addiu t0, t0, DE_CELL

; diary: x of the unit (+4) and of the size (+0x24) in the entry places (0x08AA2170, 0x30 bytes each; 4-7 fish,
; 8-11 insects)
.macro de_row, at, unit, num
    .org at + 4 :: .halfword unit + DE_SHIFT
    .org at + 0x24 :: .halfword num + DE_SHIFT
.endmacro
de_row 0x08AA2230, 113, 105
de_row 0x08AA2260, 113, 105
de_row 0x08AA2290, 108, 100
de_row 0x08AA22C0, 108, 100
de_row 0x08AA22F0, 101, 94
de_row 0x08AA2320, 101, 94
de_row 0x08AA2350, 96, 89
de_row 0x08AA2380, 96, 89

.org catch_end
