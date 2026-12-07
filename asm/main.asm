; EBOOT patch entry point. Assembled by `boku4 build --eboot` (src/boku4/eboot.py).
; The build passes BASE_ELF and OUT_ELF (paths), HEADERSIZE (vaddr minus file
; offset, the same for every segment) and FREE_START/FREE_END (our free space
; after the original bss). Addresses are virtual addresses at the fixed load
; base 0x08804000. Layout and conventions: research/eboot.md.
;
; Convention for feature files: each one starts in free space, puts its bodies
; there, defines <name>_end, places its hooks with .org, and ends with
; `.org <name>_end` so the next file continues in free space.

.psp
.open BASE_ELF, OUT_ELF, HEADERSIZE

.include "asm/macros.asm"

.org FREE_START
.include "asm/hello.asm"
.include "asm/vwf.asm"
.include "asm/shade.asm"
.include "asm/pagetime.asm"
.include "asm/numbers.asm"
.include "asm/choice.asm"
.include "asm/nameentry.asm"
.include "asm/ebtext.asm"
.include "asm/menus.asm"
.include "asm/qixmenu.asm"
.include "asm/shopmenu.asm"
.include "asm/bubbles.asm"
.include "asm/guides.asm"
.include "asm/ctrl.asm"
.include "asm/sumo.asm"
.include "asm/prompts.asm"
.include "asm/purse.asm"
.include "asm/catch.asm"
.include "asm/pencil.asm"
.include "asm/subs.asm"
.include "asm/vox.asm"

; The translation area (docs/payload-format.md): everything made from the translation (EBOOT strings,
; name slots, the subtitle packs) is written by Python after the code record is applied
; (src/boku4/tldata.py), so this code never changes with the translation. Header: u32 movie pack,
; u32 voice pack (absolute addresses, 0 = none), then the data, up to FREE_END.
.align 16
tl_area:
.notice "TL_AREA " + tohex(tl_area, 8)

.if org() > FREE_END
  .error "free space overflow: grow FREE_SIZE in src/boku4/eboot.py"
.endif

.close
