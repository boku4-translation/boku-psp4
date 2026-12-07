# EBOOT (S02)

Findings about `PSP_GAME/SYSDIR/EBOOT.BIN` and how we patch it. Code: `src/boku4/prx.py` (ELF/PRX), `src/boku4/eboot.py` (pipeline), `asm/` (our patches). Addresses below are **virtual addresses at the load base 0x08804000** unless marked "rel" (relative to the module, as in the PRX's own vaddrs) or "file".

## Decryption
- `EBOOT.BIN` is an encrypted `~PSP` container (module name `bn4_main`, tag 0xC0CB167C, type 1). `BOOT.BIN` is all zeros, so there is no plain copy on the disc.
- `pspdecrypt` (GPLv3, run as a separate program) produces a 3,809,220-byte ELF. Its SHA-256 is pinned in `eboot.DECRYPTED_SHA256`.
- Cross-check: PPSSPP's own dump (`memstick/PSP/SYSTEM/DUMP/UCJS10095_EBOOT.BIN`, made with `DumpFileTypes = 3`) is identical over those 3,809,220 bytes, followed by 348 bytes of trailing buffer junk. Two independent decryptors agree.

## The decrypted module
- A relocatable PRX (`e_type` 0xFFA0), MIPS Allegrex, with 288 named section headers (compiler output; `.comment` and debug-style names are present).
- Program headers:

| # | Type | Rel vaddr | File size | Mem size | Contents |
|---|---|---|---|---|---|
| 0 | LOAD (RWX) | 0x000000 | 0x2BAF88 | same | `.init`, `.text`, import stubs, export tables, module info, `.eh_frame`, `.rodata*` |
| 1 | LOAD (RW) | 0x2BAFC0 | 0x6A50 | 0x2FCAC | `.data`, `.sbss`, `.bss` |
| 2 | 0x700000A0 | – | 0xDC708 | – | PSP relocations, 112,865 entries |

- File offset = rel vaddr + 0xC0 for both loadable segments.
- The program header table ends at file 0x94 and segment 0 starts at file 0xC0, so the gap has room for exactly one more header.
- Module info is at rel 0x26167C (the first header's `p_paddr` holds its file offset, which is the PSP convention). The module exports five libraries: the standard module parameters, plus large function and variable tables that the minigame PRXs presumably import (to confirm in S05). There is no newlib heap-size export.

### Relocations
- Entries are 8 bytes: `r_offset`, then `r_info` = type | ofs_base << 8 | addr_base << 16.
  - The patched word is at `segment[ofs_base].vaddr + r_offset`.
  - The value added is `load_base + segment[addr_base].vaddr`.
- Types used: R_MIPS_32 (2), R_MIPS_26 (4), HI16 (5) and LO16 (6). Each HI16 pairs with the next LO16 in table order, and the high half is rounded so that the sign-extended low half lands on the target.
- **Verified:** relocating with these rules at 0x08804000 reproduces PPSSPP's live memory at every relocation site PPSSPP had not replaced with JIT block markers, across text, rodata and data. The only differences are 5 data words the game rewrites at runtime.

## Load base
- PPSSPP 1.20.4 loads `bn4_main` at **0x08804000** (debugger `hle.module.list`), which is the standard base for a main module.
- The module occupies 0x2EAD00 bytes, which is 0x2EAC6C (end of bss) rounded up.

## Free-space strategy (decided)
We convert the module to a **static ELF (`ET_EXEC`) at 0x08804000**: `prx.to_static(MAIN_BASE, FREE_SIZE)`.
1. Apply every relocation at 0x08804000, and make every vaddr absolute.
2. Drop the relocation segment and the section headers.
3. Segment 1's bss becomes file bytes (zeros), and `FREE_SIZE` (0x20000 = 128 KB; 0x40000 = 256 KB since S14, for the movie subtitles' pixels; 0xA0000 = 640 KB since S15, for the movie credit captions) more zero bytes follow it, starting at 0x08AEEC70 (end of bss, 16-aligned). Our code and data go there.
4. File offset = vaddr - 0x08803F40 for every segment (`HEADERSIZE`), so one armips `.open` covers the whole file.

Why this one:
- Every address is fixed, so armips patches use plain absolute addresses. There is no relocation bookkeeping for our code, and hooks can be placed anywhere.
- It adds no new segment, and the file is smaller than the original (relocations dropped).

Rejected alternatives:
- **A new PT_LOAD in the spare header slot, or segment 1 extended, kept as a PRX.** Every hook outside an existing `jal` and every reference from our code would need new relocation entries. We would also have to drop section headers or add a `.rel` section, because PPSSPP prefers section relocations when sections exist. This is workable, for example by assembling twice at two bases and diffing to find the relocation sites, but it isn't needed while the base is fixed.

Checked in PPSSPP: the plain PRX, the static ELF and the static ELF with 256 KB of free space all boot to the title. With free space, `hle.module.list` shows the larger module at 0x08804000.

**Open risks**
- Real hardware (CFW) loading a static main module at 0x08804000 is untested; our test target is PPSSPP (D-001.9). If a real-hardware path is ever needed, use the PRX alternative above.
- Memory headroom: the free space comes out of user memory the game might expect to be free. 128 KB has been fine up to the title; the full sweeps in S07 and S17 will show whether it holds. Grow it only when needed.

## Patch records (what ships)
- `boku4 build --eboot` assembles `asm/main.asm` against the base ELF and writes `build/eboot.patch.json` (`boku4-eboot-patch/1`). It then applies that record to the base to make the EBOOT that goes into the ISO. armips' own output is only used to derive the record, and `apply_record` must reproduce it exactly (`result_sha256`).
- Ops:
  - `{"at", "data"}` holds only words that differ from the base, one op per run of changed words.
  - `{"at", "copy_from", "size"}` re-uses original instructions that a hook displaced (the `copyorig` macro in `asm/macros.asm`). The patcher fills these from the user's own base, so no original bytes are in the record.
- Header changes and relocation are not ops: they are a deterministic transform of the user's decrypted EBOOT (`to_static`).
- Words in the free space that we leave as zero (for example `nop`) equal the base and are not in the record.

## Boot flow (first map of the code)
- **Procs.** A table of 26 named "procs" (scenes) sits at 0x08ABEFC8: 12-byte entries, a name pointer plus two slots filled at runtime. Names include SysDataLoad, ProcMenu, BumperMain, MovieProc, TitleMain, MapMain, the submenus, DayStart/DayEnd, SaveGame/LoadGame and the minigames.
- **Switching.** `set_next_proc(name)` at 0x088D2A24 switches procs by name (string compare against the table). Most callers tail-call it with a name loaded from the table.
- **BumperMain** at 0x088A8400:
  - It makes four calls (0x088A8464 to 0x088A8480). The first is setup the title needs; the other three show the logos.
  - It then calls `set_next_proc("InitialStart")`, followed at once by `"TitleMain"`.
  - Unpatched, the title appears about 12 s after launch.
- **Debug leftovers.** The EBOOT also holds strings for a settings file (`/work/bn4.ini`), file and bone selectors, and a NOW/LAST/NEXT proc display. These may help the S03 harness and S07 warp states. Not explored yet.

## Hello patch (`asm/hello.asm`)
- **What it does.**
  1. It hooks the first BumperMain call: a `j` into free space over the call and its delay slot.
  2. It runs the displaced pair through a copy op.
  3. When the flag byte `boku4_skip_logos` (in free space, default 1) is set, it jumps past the three logo calls.
- **Result.** The title appears about 4 s after launch instead of about 12 s, 3 of 3 runs. At `emu --wait 20` the patched build matches the title reference (distance 0.6), while the original is still mid camera-pan (15.3).
- **Findings.**
  - Skipping all four calls left a black screen or crashed PPSSPP itself (host access violation, about half the launches, with or without the debugger attached).
  - Keeping only the last logo hung on a black screen.
  - Keeping the first call is clean.
  - Lesson: "process still alive" is not a boot check. Use a capture timeline.

## Loader-stub idea (time-box): rejected
The idea: ship a small plain EBOOT of our own that loads the still-encrypted original, patches it in memory and starts it, so the patcher would need no decryption. We judged it on paper (well under the 2-hour box) and did not prototype it:
- On real hardware, an encrypted *main* executable is meant to be started by `sceKernelLoadExec`, which replaces the caller, so there is no chance to patch it first. Loading it as a sub-module from user mode is doubtful without kernel help (a CFW plugin). Only PPSSPP would reliably accept it.
- The game would then load at a dynamic address next to our stub, so every hook would need runtime relocation. That is exactly the bookkeeping the static base avoids.
- Building a valid stub PRX needs a PSP SDK toolchain, which we don't have; armips alone would mean hand-making the ELF, imports and module info.
- The gain is small: D-001.8 already accepts local decryption, and the pspdecrypt path is simple and cross-checked.

Distribution method: recorded as D-005 in DECISIONS.md.
