# Boku no Natsuyasumi 4: English Patch (players' guide)

An unofficial fan translation of *Boku no Natsuyasumi 4: Setouchi Shōnen Tanteidan, Boku to Himitsu no Chizu* (PSP, UCJS-10095). The patcher turns your own copy of the game into an English one. It contains no game data: everything Sony made comes from your ISO and stays on your computer.

## Install in 3 steps (Windows)

1. **Get your ISO.** Dump your own UMD of the game to an ISO file. The patcher only accepts the exact disc it was made for: UCJS-10095, disc version 1.02. It checks this before doing anything.
2. **Get pspdecrypt.** The game's program file is encrypted, and the patcher uses the free tool pspdecrypt (by John-K, GPLv3) to decrypt it on your computer. It is not included in this download. Get version 1.0 for your system from <https://github.com/John-K/pspdecrypt/releases/tag/1.0> and put `pspdecrypt.exe` in this folder, next to `boku4-patcher.exe`. (You can also pick it in the patcher window.)
3. **Patch.** Run `boku4-patcher.exe`. Choose your ISO, choose ISO or CSO output, and press **Patch**. It takes about 10 to 15 minutes. Then play the new file in an emulator such as [PPSSPP](https://www.ppsspp.org/), or on a PSP that runs ISO or CSO files.

The output is a new file. Your original ISO is never changed.

## Output formats
- **ISO**: the full-size disc image (about 640 MB).
- **CSO**: a compressed image (about 460 MB) that PPSSPP and PSP custom firmware read directly.
- **CHD**: a compressed image (about 390 MB) for emulators that read CHD, such as PPSSPP. Only offered if `chdman` (from the MAME tools) is installed and on your PATH.

## Command line
`boku4-patch.exe` in the same folder is the command-line patcher:
```
boku4-patch.exe patch "My Game.iso" --out "Boku4-English.iso"
boku4-patch.exe patch "My Game.iso" --out "Boku4-English.cso" --format cso
```
Options: `--pspdecrypt PATH` if pspdecrypt is elsewhere, `--translation FOLDER|FILE` for a custom translation (below), `--lang` for another language in the payload.

## Custom or edited translations
Anyone can change the English (see `docs/contributing-translation.md` in the source code). If someone gives you an **edits file** (a small `.tsv` of changed lines) or a **translation folder**, choose it in the patcher's "Custom translation" field, or pass `--translation`. The patcher applies it over the shipped translation. An edits file made for an older version reports conflicts instead of guessing.

## macOS and Linux
There is no tested build for macOS or Linux yet. Both can run the patcher from the source code with [uv](https://docs.astral.sh/uv/): `uv run boku4 gui`, or `uv run boku4 patch ISO --out OUT` (the macOS build is beta). Put the pspdecrypt binary for your system next to the source folder or pass `--pspdecrypt`.

## If something goes wrong
- *"is not UCJS-10095 v1.02"*: your ISO is a different version or a bad dump. Dump the disc again.
- *"pspdecrypt not found"*: step 2.
- *"payload file ... is missing or damaged"*: unzip the download again; keep the `payload` folder next to the patcher.
- The patcher needs about 2 GB of free space in your temporary folder while it works.

## Licences
- Code: MIT (`LICENSE`). Translation, font, drawings and documentation: CC BY-SA 4.0 (`LICENSE-CC-BY-SA-4.0`).
- Bundled software (Python, numpy, Pillow, Tcl/Tk and others): see `third_party/` in the release zip.
- pspdecrypt is a separate program under GPLv3 that you download yourself; the patcher only runs it.

*Boku no Natsuyasumi* is a trademark of its owners. This project is not affiliated with or endorsed by them.
