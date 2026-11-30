; Draw positions of the bigger speech bubbles (S12, D-020.3; textures/en/bubbles.toml).
;
; The game draws a sprite at its top-left corner, with the size from the BUV table. The tables below are data
; in the EBOOT: s16 x, y after each s16 sprite number, which stays. A bubble grew from 64x48 to 84x64, so one
; whose tail is at the bottom moves up 16, and one whose tail is on the right moves left 20. Labels are
; centred in the bubble's oval (its height without the 4 rows of the tail).
;
; Generated positions: label x = bubble x + (84 - label w) / 2, y = bubble y + 30 - label h / 2.

.macro bub_at, at, xpos, ypos
    .org at
    .halfword xpos, ypos
.endmacro

bubbles_end:

; the desk: bubbles at 0x08AA0948, labels at 0x08AA090C, 6 bytes each; the last one ("back") keeps its small bubble
bub_at 0x08AA094A, 345, 154       ; item 0
bub_at 0x08AA090E, 366, 170       
bub_at 0x08AA0950, 394, 74        ; item 1
bub_at 0x08AA0914, 405, 85        
bub_at 0x08AA0956, 281, 161       ; item 2
bub_at 0x08AA091A, 296, 177       
bub_at 0x08AA095C, 217, 96        ; item 3
bub_at 0x08AA0920, 231, 107       
bub_at 0x08AA0962, 235, 157       ; item 4
bub_at 0x08AA0926, 252, 168       
bub_at 0x08AA0968, 150, 153       ; item 5
bub_at 0x08AA092C, 159, 164       
bub_at 0x08AA096E, 146, 101       ; item 6
bub_at 0x08AA0932, 168, 117       
bub_at 0x08AA0974, 85, 156        ; item 7
bub_at 0x08AA0938, 107, 172       
bub_at 0x08AA097A, 96, 104        ; item 8
bub_at 0x08AA093E, 119, 120       
bub_at 0x08AA0944, 379, 234       ; back

; the insect set: bubble and label share a 12-byte entry at 0x08AA2E9C (s16 bubble, x, y, label, x, y)
bub_at 0x08AA2E9E, 333, 127       ; item 0
bub_at 0x08AA2EA4, 346, 138       
bub_at 0x08AA2EAA, 351, 43        ; item 1
bub_at 0x08AA2EB0, 357, 59        
bub_at 0x08AA2EB6, 351, 0         ; item 2
bub_at 0x08AA2EBC, 373, 11        
bub_at 0x08AA2EC2, 16, 91         ; item 3
bub_at 0x08AA2EC8, 38, 107        
bub_at 0x08AA2ECE, 310, 59        ; item 4
bub_at 0x08AA2ED4, 316, 75        
bub_at 0x08AA2EDA, 126, 118       ; item 5
bub_at 0x08AA2EE0, 144, 129       
bub_at 0x08AA2EE6, 106, 8         ; item 6
bub_at 0x08AA2EEC, 127, 24        

; the diary: 0x08AA27B4; only the bubbles with the tail at the bottom move
bub_at 0x08AA27B6, 47, 39         
bub_at 0x08AA27BC, 47, 63         
bub_at 0x08AA27C2, 47, 87         
bub_at 0x08AA27C8, 47, 121        
bub_at 0x08AA27CE, 47, 141        

.org bubbles_end
