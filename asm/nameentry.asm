; Name entry (S08, D-007.3): the save title's text for each name key.
;
; The name is stored as key indices; the save dialogs turn it into the save title through a pointer per
; index (200 at 0x08AC0658) into small UTF-8 slots from 0x08AB2434 to 0x08AB272C (several indices share
; a blank slot). Our text for each slot, NUL-padded to the slot's room, is translation data: Python writes
; it after the code record (src/boku4/tldata.py, translation.name_slots; docs/payload-format.md). No code.
