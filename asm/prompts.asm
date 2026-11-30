; The field prompts at the bottom of the screen (S12): room for an English row under the Japanese.
;
; 0x08829BC4 draws the prompt whose flag is set (object +0: 0x80 stop dancing, 0x40 close the controls help,
; 1 jump in, 2 fish, 4 ditch cover, 8 concrete block, 0x10 tree, 0x20 call the boat) as one sprite of the
; texture sysdata.bin[18] through 0x088F2C44 (a1 = texture 13, a2 = sprite, a3 = x, t0 = y, t1 = t2 = -1:
; the size comes from the BUV table). y was 250 or 251 with 18-row sprites; textures/en/prompts.toml makes
; the sprites 30 rows tall, so they start 12 rows higher.

FP_Y          equ 239

prompts_end:

.macro fp_lift, at
    .org at
    addiu   t0, zero, FP_Y
.endmacro

fp_lift 0x08829CA4     ; sprite 7
fp_lift 0x08829CD4     ; 9
fp_lift 0x08829D30     ; 8
fp_lift 0x08829D60     ; 0, 1, 6
fp_lift 0x08829DB0     ; 2
fp_lift 0x08829E24     ; 3
fp_lift 0x08829E74     ; 4
fp_lift 0x08829EA4     ; 5

.org prompts_end
