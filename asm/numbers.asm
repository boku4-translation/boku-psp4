; Number fields (S08): Arabic digits instead of kanji numerals.
;
; A number field in a string is 0x800A, a variable, 0x8007, 0x8007. When a message opens,
; 0x088E6DC0 writes the variable's value over those words as up to 3 digit cells taken from
; a 10-entry table, with 0x8007 for leading zeros (research/text-effects.md). The script
; entry 0x088E6F04 passes the kanji numeral table 0x08AC1BA4; its twin 0x088E6F10 passes
; 0x08AC1B90, the full-width digit cells 0x034-0x03D, which hold our Latin digits. English
; text wants those, so the kanji entry gets the digit table too.

NUM_TABLE_LO   equ 0x088E6F0C   ; addiu a2, a2, 0x1BA4 (low half of the table address)

numbers_end:

.org NUM_TABLE_LO
    addiu   a2, a2, 0x1B90

.org numbers_end
