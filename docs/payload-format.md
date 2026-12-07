# Payload format

The payload is everything the patcher ships besides its own code. It holds **only our work**: our translation, our font, our texture specs and drawings, the OFL overlay fonts, and a patch record for the EBOOT made of our bytes plus "copy from original" ops. Everything that comes from the game is read from the player's own ISO at patch time.

## Layout
```
payload/
  manifest.json            format, version, source hashes, every file below with its SHA-256
  LICENSE, LICENSE-CC-BY-SA-4.0   our code (MIT); our font, translation and drawings (CC BY-SA 4.0)
  eboot.patch.json         the code record (format boku4-eboot-patch/2; see below)
  translation/             layout.toml, movie-cues.tsv, glyphs.tsv (D-006), <lang>/*.tsv (our English, ids
                           only, no Japanese; shipped without the `#` translator comments, which quote
                           the Japanese in romaji)
  font/                    latin.txt, compose.tsv, charmap.tsv, twins.tsv, overlay/ (OFL fonts + licences)
  textures/<lang>/         texture specs (.toml) and our own PNGs
```
`manifest.json`:
```json
{"format": "boku4-payload/1", "version": "<release version>",
 "iso_sha256": "<UCJS-10095 v1.02>", "eboot_decrypted_sha256": "<...>",
 "langs": ["en"], "files": {"translation/en/day01.tsv": "<sha256>", "...": "..."}}
```
`boku4 payload` writes it from the repo and `boku4 audit payload` checks it (no copied run of 63 bytes or more and no pixel block that matches the disc, EBOOT included; no CJK outside the allowlist, every file listed with the right hash).

## The EBOOT: code record plus translation data
The EBOOT is built from two parts:

- **Code record** (`eboot.patch.json`, format `boku4-eboot-patch/2`): armips assembles `asm/main.asm`, which includes nothing made from the translation. The record holds our code bytes and copy ops, plus `tl_area`: the first and one-past-last vaddr of the free space after our code.
  - Ops: `{"at", "data"}` holds only words that differ from the base, one op per run of changed words. `{"at", "copy_from", "size"}` re-uses original instructions that a hook displaced (the `copyorig` macro in `asm/macros.asm`); the patcher fills these from the user's own base, so no original bytes are in the record.
  - Header changes and relocation are not ops: they are a deterministic transform of the user's decrypted EBOOT (`to_static`, research/eboot.md).
- **Translation data** (`src/boku4/tldata.py`, made by Python from the TSVs at build and patch time):
  - fixed-address writes: the EBOOT strings written in place (save dialogs, Yes/No), the beetle-name pointer table `0x08AA7384`, the name-entry save-title slots;
  - the translation area at `tl_area`: a header (`u32 subs`, `u32 vox`: absolute addresses of the movie and voice subtitle packs, 0 = none), then the beetle names, `subs.bin` and `vox.bin`. `asm/subs.asm` and `asm/vox.asm` read their pack through the header and draw nothing when it is 0.

`boku4 build --lang` and `boku4 patch` both apply the record and then the translation data, so the dev build and the patcher make the same EBOOT. Neither the player nor the patcher needs armips.

## What the patcher does
1. Verify the ISO's SHA-256 (UCJS-10095 v1.02).
2. Unpack it into a temporary workspace (the same layout as `disc/`) and index the Japanese text structure there (`extract`, `script-pack`): ids, duplicate groups and layout. Nothing is written next to the payload or kept after the run.
3. Decrypt the EBOOT with pspdecrypt (a separate GPL program), make the static base, apply the code record and the translation data.
4. Run the same build as `boku4 build --lang` from the payload's translation, or from `--translation <dir|file>`: a folder replaces `translation/<lang>/`; an edits file (`boku4 apply-edits` format) is applied over the shipped TSVs first.
5. Write ISO, CSO (our own CISO writer) or CHD (only if `chdman` is found).
