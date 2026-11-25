# PPSSPP harness (S03)

What the test harness can do and the game facts it relies on. Code: `src/boku4/ppsspp.py`, `smoke.py`, `emu.py`. PPSSPP setup: [TECHNICAL.md](../TECHNICAL.md#ppsspp-configuration-portable).

## Debugger capabilities (PPSSPP 1.20.4 WebSocket)
| Need | How | Notes |
|---|---|---|
| Memory read/write | `memory.read` / `memory.write` (base64), `memory.read_u32` | Virtual addresses. 24 MB of user RAM reads in about a second |
| Buttons | `input.buttons.press` {button, duration in frames}, `input.buttons.send` {buttons: {name: bool}} | Names: cross circle square triangle up down left right start select ltrigger rtrigger |
| Savestate save | **No WebSocket event.** Post F2 (PPSSPP's default save-slot-0 hotkey) to the window, wait for `memstick/PSP/PPSSPP_STATE/UCJS10095_1.02_0.ppst`, copy it | `ppsspp.save_state`. Windows only, and the window must exist (not minimized) |
| Savestate load | Command line `--state=<path>` at launch | `ppsspp.launch(..., state=)`. The game is at the saved point about 0.5 s after the debugger connects |
| Screenshot | Win32 PrintWindow of the client area | `gpu.buffer.screenshot` fails while paused (S01) |

Savestates hold game memory, so they live in `work/states/` only.

## Path to the first dialogue (new game)
- Circle every 2.5 s goes through the title, "new game", name entry (the default name is accepted as typed) and the confirm box.
- From the 13th press on, alternate START and circle: START skips the opening movie, which circle does not.
- The first field scene (bus stop) opens with a dialogue at about 55 s from launch.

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
