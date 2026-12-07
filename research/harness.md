# PPSSPP harness (S03)

What the test harness can do and the game facts it relies on. Code: `src/boku4/ppsspp.py`, `smoke.py`, `emu.py`. PPSSPP setup: [TECHNICAL.md](../TECHNICAL.md#ppsspp-configuration-portable).

## Debugger capabilities (PPSSPP 1.20.4 WebSocket)
| Need | How | Notes |
|---|---|---|
| Memory read/write | `memory.read` / `memory.write` (base64), `memory.read_u32` | Virtual addresses. 24 MB of user RAM reads in about a second |
| Buttons | `input.buttons.press` {button, duration in frames}, `input.buttons.send` {buttons: {name: bool}} | Names: cross circle square triangle up down left right start select ltrigger rtrigger |
| Walking | `input.analog.send` {x, y, stick: "left"} (`Debugger.analog`) | The field walks with the **stick only**; the d-pad just turns Boku (S07) |
| Savestate save | **No WebSocket event.** Post WM_COMMAND for the menu item File > Save state (id 40034 in 1.20.4, looked up by its text) to the main window, wait for `memstick/PSP/PPSSPP_STATE/UCJS10095_1.02_0.ppst`, copy it. The old F2 hotkey stopped working when PPSSPP rewrote `controls.ini` without the Save State mapping (S07); `launch` now puts F2/F4 back, and the menu command needs neither focus nor a key map | `ppsspp.save_state`. Windows only, and the window must exist (not minimized) |
| Savestate load | Command line `--state=<path>` at launch; in a running emulator copy the file into slot 0 and post File > Load state (40035) | `ppsspp.launch(..., state=)`, `states.load_state`. A load lands about 0.1 s after the post: `load_state` writes a marker to `0x08800000` (user RAM below the EBOOT, zero in every state) and waits until the state's RAM replaces it (S15) |
| Screenshot | Win32 PrintWindow of the client area | `gpu.buffer.screenshot` fails while paused (S01) |

Savestates hold game memory, so they live in `work/states/` only.

## Path to the first dialogue (new game)
- Circle goes through the title, "new game", name entry (the default name is accepted as typed) and the confirm box; START skips the opening movie, which circle does not.
- S15: `smoke.to_first_dialogue` taps (`Debugger.tap`, no wait for the reply) circle every 0.15 s and START every sixth tap, polling RAM between taps (`ppsspp.wait_until`). The first dialogue is up 13 s after the debugger connects (it was 45 s with a press every 2.5 s and START only after 30 s).
- New-game cache: the first run on a build saves `work/states/newgame/<ISO sha256>.ppst` at the first dialogue; `smoke`, `states --base` and probes start from it on that build (`smoke.launch_at_dialogue`, `smoke --fresh` plays the path). The key is the ISO's hash because a state holds that build's code and text.
- The opening, tapping circle every 0.2 s from the first dialogue, ends with free control in Boku's room after about 109 s; its longest gap with no dialogue is about 11 s, so `states` takes 15 s without text (after at least 90 s) as the end.

## Speed (S15)
- **No unthrottle.** PPSSPP 1.20.4 has no debugger event or menu item for the speed limit; its hotkeys (`Fast-forward`, `SpeedToggle`, `Alt speed 1` with `FrameRate = 0`) read the keyboard through Raw Input, so keys posted to the window (WM_KEYDOWN, Post or Send) do nothing (vblanks stay at 60/s in `gpu.stats.get`). Real keystrokes (SendInput) would need the window in the foreground, so the harness does not use them.
- `NotificationPos = -1` in the harness ini hides PPSSPP's notices ("State loaded" showed in captures once loads stopped waiting 3 s).
- Measured on `build/boku4-en.iso`: `smoke` 48 s before, 22 s on a fresh build (13 s path plus hashing the ISO and saving the cache), 11 s with the cache and two extra strings. `states --base` (all 31 days) 530 s. A `sweep` day is mostly walking until someone talks (44 s for day 2), so it barely changed.

## Dialogue detection (RAM)
- `0x08ADC584` (static global in EBOOT bss, vaddr) points to the message object.
- The message object is `0x0917DCB0` on the original. Its field **+0x20** points to the string being shown, as u16 glyph indices.
- Before the first dialogue the pointer is outside RAM (or not at a glyph), from boot through the opening.
- At the first dialogue it points to `0x08F408CC`, in the loaded map event data.
- Found by searching a RAM dump for the encoded on-screen text, then following pointers back to a static global. Two other objects also point at the string, via the global `0x08ADD868` (+0x1A8, +0x298); they are unused so far.
- `smoke` decodes the string with glyphs.tsv into `work/smoke.txt`, which gives a text check on top of the image.

## Gate results (2026-11-25)
- `boku4 smoke` on the original ISO: dialogue at 57 s, string at 0x08F408CC, and the decoded text equals the on-screen text.
- Savestate round-trip: saved at the first dialogue, then loaded with `--state=`; the same string pointer is back within 0.5 s.

## Game state and warp states (S07)
- `0x08AC5BDC` (static global) points to the game state: **+0x1C day** (1-31, August; the setter `0x08805E4C` clamps to 1..31), +0x1D hour, +0x1E minute, +0x2A the player's name. Found from the save title format at `0x08AB2398` (the day comes from `0x088060CC`).
- `0x08AC272D`: the period flag (1 morning, 2 night; 2 gives the night lighting).
- New game: `0x0892D838` sets day 1, 15:00 and the period flag 1. Next day: `0x0892D6B0` sets 07:00, day + 1 and the period flag 1.
- **Map loads re-derive the hour** (back to 15:10 on day 1 after a room change, wherever we write +0x1D), so warps set the day and the period only; the hour source is not found yet.
- Writing the day in the middle of the opening breaks the scene chain (black screen): the next arrival event needs day 1. Warps start from free control.
- **`boku4 states`:** plays the new-game path through the opening until no text has shown for 30 s (Boku's room, day 1, free control, about 150 s) and saves `work/states/base-free.ppst`. For each day N it reloads that base, writes day N, 07:00 and the morning flag, and walks out of the room (stick up 2.5 s, then left with a little up while pressing circle: the sliding door opens on circle) until another map is on screen, so the next map loads under day N. `--check` reloads every `dayNN.ppst` and requires the day to read back and a live picture.
- Not covered yet: the endings (day 31 night and after), and whether each day's own events fire on the first map (the hallway outside the room has none). The event condition (0x0B, var 5, v) matches the voice-clip day in 109 events (research/surfaces.md), but the evaluator that reads var 5 is not found yet.

- **Any map (`boku4 warp MAP`, S12):** the room change `0x08839024` has the next map's name on its stack at `0x088390B4`; replacing it there loads another map. Boku's position is three floats at `0x08F87A8C` (x, 0, z; a copy at `0x08F87A98`). Interaction zones are quads in the map's child 0, after the event list (first the exits, then zones 0, 1, 2 ... of the examine events). The fishing rod is script variable 0xE8. A savestate keeps the old program code, so a changed `asm/` file needs new states.

## Menu sweeps (S08)
- **`boku4 menus [sweep] [steps...]`** loads a savestate made on the tested ISO (default `work/states/en-base.ppst` on `build/boku4-en.iso`), writes `--poke addr=hex` / `gs+off=hex` (relative to the game state) after the load, then plays `button:wait[:name]` steps (`w` = only wait) and captures the named ones to `work/menus/<sweep>/NN-name.png`. Named sweeps live in `boku4.menus.SWEEPS` (`desk`: square opens the desk sub-screen, circle the diary).
- The English base state comes from `states.make_base` on the English ISO (about 150 s); remake it after a rebuild that moves files.
- **The proc table at `0x08ABEFC8` keeps its two slots zero at runtime** (read in RAM on the English base state), so it does not lead to the submenu code.
- **The desk** (`ProcSubmenuMain`): a tabletop of items with a hand pointer (left/right/up/down move it, labels are textures). Circle calls `0x088607E4`, which maps the pointer's item (desk object +0x200) to a result, and `0x088626D8` starts the proc for it by name through the jump table `0x08AA0A0C` (0 diary, 1 insect, 2 fish, 3 item, 4 food, 5 eraser, 6 back, 7 medals, 8 config). Procs are C++ tasks registered by name ("ProcSubmenuInsect", ...) at static init (`0x08861664`). The gates, all on script variables (game state +0x9978 + n, read by `0x08806498`): **fish** needs variable 0xE8; **food** needs a non-zero byte among variables 0xD3-0xDB (`0x08806704`); **eraser** needs one of 31 eraser slots with the byte +0x16 non-zero (the gate loop at `0x08860A8C`). Slots are 40 bytes in an array at `**0x08ADE9F4` (`0x089A5334` returns slot n, n < 31); the submenu lists slots whose u16 +6 (count) is non-zero; +0 and +2 are u16 counters (wins/losses), +5 a flag. Poke `menus.ERASER_OK` (all 31 owned, one each) through a pointer chain (`*addr*off+off=hex`); insect, item and medals always open. Pokes and paths are in `boku4.menus.SWEEPS` (`desk-fish`, `desk-food`, `desk-item`, `desk-insect`, `desk-medal`, `desk-eraser`, `desk-config`).
- Pointer paths from the diary: left 1 fishing gear, 2 food, 3 Monster Erasers, 4 medals, 5 back; right 1 back, then up = insect set (cage); right 3 = erasers, then up = bug net (no submenu), then right = item guide (bag); left 4 (medals) then up = config (the wrench, result 8). The pointer cycles through these items only; the map, calendar, purse and photo are not selectable on day 1. R gives result 9 only when a character state allows it (`0x0885DEF4`).
