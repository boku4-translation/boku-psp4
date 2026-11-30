; The controls help (SELECT; CTRL texts): the right column starts further left, so that the longest English row
; ends on the screen. Each row is drawn by its own call with constants (a3 = item, t0 = x, t1 = y).

CTRL_DX       equ -30

ctrl_end:

.org 0x0883A340 :: addiu t0, zero, 254 + CTRL_DX     ; item 6
.org 0x0883A398 :: addiu t0, zero, 254 + CTRL_DX     ; 7
.org 0x0883A3F0 :: addiu t0, zero, 254 + CTRL_DX     ; 8
.org 0x0883A448 :: addiu t0, zero, 282 + CTRL_DX     ; 9
.org 0x0883A4A0 :: addiu t0, zero, 282 + CTRL_DX     ; 10
.org 0x0883A4F8 :: addiu t0, zero, 254 + CTRL_DX     ; 11
.org 0x0883A550 :: addiu t0, zero, 254 + CTRL_DX     ; 12

.org ctrl_end
