# Third-party notices

Our own code is under [MIT](LICENSE). Our translation, Latin font and drawings are under [CC BY-SA 4.0](LICENSE-CC-BY-SA-4.0). This repository and the patcher contain **no data from the game**: the patcher reads your own disc image and builds the English version on your machine.

## Included in this repository
| Part | Licence | Where |
|---|---|---|
| Dosis, Knewave, Nunito, Patrick Hand (fonts used to draw English onto textures) | SIL Open Font License 1.1 | `font/overlay/`, each with its OFL text |

## Bundled in the patcher download
The frozen patcher bundles Python, NumPy, Pillow, Tcl/Tk and the PyInstaller bootloader. Their licences are in the release's `third_party/` folder, with a list in `third_party/README.txt`.

## Run as separate programs (never included)
These tools are installed by you and called as separate programs. Their code is not part of this project. Versions and licences are in [TECHNICAL.md](TECHNICAL.md), "External tools".
- **pspdecrypt** (GPLv3): decrypts the game's EBOOT. The patcher needs it; you get it yourself (see [docs/README-player.md](docs/README-player.md)).
- **chdman** (GPL-2.0+ / BSD-3, optional): CHD output.
- Development only: PPSSPP (GPLv2+), armips (MIT), vgmstream (ISC-style), 7-Zip (LGPL), faster-whisper (MIT), capstone (BSD-3).

*Boku no Natsuyasumi* and the game belong to their owners. This is an unofficial fan project, not affiliated with or endorsed by them.
