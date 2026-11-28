# Endings: how the epilogue is chosen

Found in S10 (review batch r5) by reading the event script, the map version table and the EBOOT. Not yet confirmed in PPSSPP (S11 tried, see "Reaching an ending in PPSSPP" below): check at least one category ending and the fallback from ending warp states.

## Trigger
- The last-morning event `A03000:014` ends with script op 0x25 (load area), area I40.
- The map version table `map_gz/evver.bin` picks the I40 map from variable 0x118: values 2 to 12 give `I40001` to `I40011`; any other value gives `I40000`.
- Variable 0x118 is set by the EBOOT function at vaddr `0x0880C050` from the medal levels.

## Which ending
| Map | Ending |
|---|---|
| I40000 | diary |
| I40001 | insects |
| I40002 | Rubber-Monsters |
| I40003 | bug sumo |
| I40004 | passwords |
| I40005 | bottles |
| I40006 | fishing |
| I40007 | suntan |
| I40008 | 50-yen game |
| I40009, I40010, I40011 | fallbacks (no gold or diamond medal) |

- **Category endings** need a gold or diamond medal in that category. With several diamonds, the game takes the first in the priority list `system/ending_branch.txt` that has not been seen in an earlier playthrough; with no diamond, the same with gold medals.
- **Fallback** (no gold or diamond anywhere): a first playthrough always gives I40009. On later playthroughs, fewer than 45 entries in a save table (probably the diary topics) gives I40011; otherwise I40009, or I40010 if the last ending was I40009.

## Not a choice
`A16200:001` (Boku's "what did I put my all into" line on the last day) is **not** a player choice. The game picks Boku's line from his best medal, separately from the ending, so the line and the epilogue can disagree. The S08 bible's "the effort choice decides the epilogue" is wrong (S11 corrects the bible).

## Reaching an ending in PPSSPP (S11, open)
- **Override byte `0x08AC5E1C` (selector `0x0880C050`, vaddr).** At entry the selector reads this byte; if it is 1 to 12 it copies it into its object (+0x1F) and clears it, and the ending is that value (value N gives map `I40` version N-1 through evver, so 2 = insects `I40001`, 10 = the first-playthrough fallback `I40009`). So writing N there before the last morning picks the ending without medals. It then writes 1 at game state +0x9F04+N and N at +0x9F04 (game state pointer `0x08AC5BDC`, offset written as +0x10000-0x60FC); how that relates to variable 0x118 (byte variables live at game state +0x9978 + var) is not checked. Callers: `0x088046B0` and a word at `0x08A688D8`.
- **The day-31 warp state does not reach `A03000:014`.** From `work/states/<iso>/day31.ppst` the morning event did not start: 6 minutes of walking the house (the corridor, Boku's room) found only examine texts. The warp writes day 31 at 07:00 and walks out of the room, which skips the wake-up sequence; the last-morning event most likely runs from there (or needs a flag the warp doesn't set). Next step: find what starts `A03000:014` (the event's trigger conditions in `M_A03000`, or a state saved just before waking on day 31 by sleeping from a day-30 night state), then write the override byte and play on. The S11 script is `work/s11/ending.py <N> <outdir> [budget] [legs]`.
