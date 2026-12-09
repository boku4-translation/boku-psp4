# Boku no Natsuyasumi 4: English Patch

An unofficial fan translation of *Boku no Natsuyasumi 4: Setouchi Shōnen Tanteidan, Boku to Himitsu no Chizu* (PSP, 2009), the fourth game in the "My Summer Vacation" series.

It's August 1985. Boku, a fourth-grader, spends the summer at his uncle's house on a small island in the Seto Inland Sea. There are bugs to catch, a secret base under the pier, eraser-monster sumo, night fishing, a picture diary to keep, and the old sea clans' treasure maps, scattered over the islands.

**[Download v1.0.0 for Windows](https://github.com/boku4-translation/boku-psp4/releases/latest)**

<p>
<img src="docs/screenshots/01-title.png" width="400" alt="The title screen with its English subtitle">
<img src="docs/screenshots/02-dialogue.png" width="400" alt="Aunt in the kitchen: Oh, Boku. I'm working hard on a yummy dinner.">
</p>
<p>
<img src="docs/screenshots/03-grandma.png" width="400" alt="Grandma on the veranda: When I sit here, I can see every single ship going by on the sea.">
<img src="docs/screenshots/04-diary-cover.png" width="400" alt="The picture diary cover during name entry">
</p>
<p>
<img src="docs/screenshots/06-movie.png" width="400" alt="A subtitled movie frame on the train: All by yourself?">
<img src="docs/screenshots/05-sumo-choice.png" width="400" alt="At the secret base: Which will you do? Bug sumo, Rubber-Monster sumo">
</p>

## What's translated
Everything you read or hear:
- **The whole script:** story and event dialogue for all 31 days and the last morning, with a new variable-width Latin font drawn in the game's dialogue style.
- **Menus and screens:** the diary, the shops, the save and load screens, the minigames and their manuals, item and insect names, and the name-entry keyboard.
- **Textures:** the title, the diary pages and day headers, fish dish cards, and signs on the field maps, in cutscene stills and on the 3D sea.
- **Subtitles** for the voiced lines and the movies, with English captions for the staff credits.

Japanese names are kept, cultural items get a short explanation in the line itself, and the jokes and puns are rewritten to work in English.

**Signs** are typeset in a seamless style, like a good fansub: wherever we reasonably could, the original Japanese signage stays visible, and the English sits next to it in a matching style (the sign's own paint, marker or lettering, in the scene's light). The English goes over the Japanese only where there's no room, as on the tiny signs out at sea. Signs in the movies, which can't be redrawn, get a caption at the top of the screen.

## What you need
- **Your own copy of the game** as an ISO: *Boku no Natsuyasumi 4*, UCJS-10095, **disc version 1.02**. The patcher checks it before doing anything.
- **pspdecrypt 1.0** by John-K ([download](https://github.com/John-K/pspdecrypt/releases/tag/1.0)). The game's program file is encrypted, and the patcher uses this free tool to decrypt it on your computer. It is not included in the download.
- **Something to play on:** an emulator such as [PPSSPP](https://www.ppsspp.org/), or a PSP with custom firmware.

## Install in 3 steps
1. **Download** the patcher zip from the [latest release](https://github.com/boku4-translation/boku-psp4/releases/latest) and unzip it. Put `pspdecrypt.exe` in the same folder.
2. **Run `boku4-patcher.exe`** and choose your ISO.
3. **Pick a format** (ISO, CSO, or CHD if you have `chdman` from the MAME tools) and press **Patch**. It takes about 10 to 15 minutes and writes a new file; your original ISO is never changed.

The full guide, the command-line patcher and troubleshooting are in [docs/README-player.md](docs/README-player.md) (it ships as `README.txt` in the zip).

**macOS and Linux:** there is no tested build yet. Both can run the patcher from this source code with [uv](https://docs.astral.sh/uv/): `uv run boku4 gui`.

## No game data included
This repository and the patcher contain only our own work: code, the English translation, our font and our drawings. Everything Sony made comes from your own ISO and stays on your computer. An audit checks every commit and every release against the original disc to keep it that way.

## Help improve the translation
Spotted a typo, a clunky line or a joke that fell flat? You can change any line and play your version without programming: see [docs/contributing-translation.md](docs/contributing-translation.md) and `boku4 reader --edit`, which opens the script with the Japanese and English side by side. Bug reports and suggestions are welcome as [issues](https://github.com/boku4-translation/boku-psp4/issues). For code, see [CONTRIBUTING.md](CONTRIBUTING.md) and [TECHNICAL.md](TECHNICAL.md).

## How we made this
This patch was made by one person who doesn't read Japanese, working with [Claude Code](https://claude.com/claude-code), Anthropic's AI coding assistant. Claude did the reverse engineering, the programming and the translation; the project owner set the direction, played and checked the builds, and made every call on style, scope and anything public. Each of those rulings is written down in [DECISIONS.md](DECISIONS.md).

The work ran in short sprints, each with a written brief and a handoff note for the next session, roughly in this order:
1. **Taking the game apart:** unpacking the disc's archives, finding the text, font, texture and movie formats, and mapping the program's text drawing in a PSP debugger.
2. **Rebuilding it byte for byte,** so every later change could be checked against an unmodified copy.
3. **The script:** extracting all of it, writing a story bible and glossary, then drafting the English with a separate review pass, keeping names, effects and jokes.
4. **Making English fit:** a new Latin font with variable-width text, horizontal dialogue, and assembly patches for menus, lists and prompts.
5. **Pictures and sound:** redrawn signs and menus, and subtitles for the voices and movies (voices transcribed with Whisper).
6. **Testing in the emulator:** save states for every day, automated sweeps and screenshots in PPSSPP, and play-testing by the owner.
7. **The patcher:** it carries only our own work and builds the English game from your copy, behind a legal audit on every commit.

## Credits
- **Translation, review and tools:** the boku4-translation project, with Claude (Anthropic) drafting and reviewing under the project's style guide and the owner's rulings.
- **Fonts on textures:** Dosis, Knewave, Nunito and Patrick Hand, under the SIL Open Font License 1.1.
- **Staff name readings** in the credit captions were checked against MobyGames.
- **Tools that made this possible:** PPSSPP and its debugger, armips, pspdecrypt by John-K, vgmstream, faster-whisper, capstone and 7-Zip.
- *Boku no Natsuyasumi 4* is by Millennium Kitchen and Sony Computer Entertainment.

### Thanks
- **[boku-ps1](https://github.com/jeapostrophe/boku-ps1)** by jeapostrophe, the English patch of the first game and this project's main inspiration: open source, easy to install, easy to retranslate.
- **obskyr**, for the translation work on the first game's PSP release.
- **Hilltop**, for the English patch of *Boku no Natsuyasumi 2*.

## Support
This translation is free. If you'd like to show support, please consider a donation to [Animal Refuge Kansai (ARK)](https://arkbark.net/en/support/donate/) or [Animal Rights Center Japan (ARCJ)](https://arcj.org/en/donate) instead.

We are not affiliated with these charities, or with Sony or the game's developers, and we accept no donations ourselves.

## Licences
- **Code and assembly** (`src/`, `asm/`, `tools/`, `tests/` and the build configuration): MIT ([LICENSE](LICENSE)).
- **Translation, font, drawings and documentation:** CC BY-SA 4.0 ([LICENSE-CC-BY-SA-4.0](LICENSE-CC-BY-SA-4.0)).
- **Third-party software and fonts:** [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

*Boku no Natsuyasumi* is a trademark of its owners. This is an unofficial fan project, not affiliated with or endorsed by Sony Interactive Entertainment or Millennium Kitchen.
