# Changelog

All notable changes to the English patch. Versions follow [Semantic Versioning](https://semver.org/).

## [1.0.0] - unreleased
The first public release. Everything below is new since the release candidate.

### Added
- The pointing hand points right at the row in every list we turned from Japanese columns into English rows: script choices, the secret-base password, clothes and drum prompts, the shop choice and the coin picker.
- The bug-sumo contest banners at the schoolyard (day and night) carry English.
- The diary cover's name strip (name entry and the save screens) has small "Grade 4" and "Class" captions.
- The tool board in the hallway by the storeroom ("Screwdriver / Hammer") is in English.
- The beetle cage view shows "mm" in English, and its header (size, date, "Caught") fits on screen.
- CHD output, tested in PPSSPP.

### Fixed
- Review fixes from the final read of the whole script (three lines and one note).
- The shop's buy screen keeps "yen" inside its frame.
- The in-game save and load lists show the player's name as typed (it came out as digits), and the file's row ("AAAA's Memories August 1") no longer has gaps or runs under the diary cover.
- The change of clothes screen's title, "Change clothes", fits inside its box.
- The staff-credit captions in the opening movie stay clear of the Japanese names on screen, and stacked credit lines sit evenly.

## [0.9.0-rc1] - 2026-12-07
The release candidate, tested by the project owner with the Windows patcher.

### Added
- The whole game in English: story and event dialogue for all 31 days and the last morning, menus, the diary, the shops, the minigames and their manuals, item and insect names, and the name-entry keyboard.
- A Latin font with variable-width text, drawn in the game's own dialogue style, with dialogue laid out horizontally.
- English on the textures: menus, the title, the diary pages and day headers, the fish dish cards, signs on the field maps, in cutscene stills and on the 3D sea, and the PSP menu picture.
- Subtitles for the voiced lines and the movies, including English captions for the staff credits in the opening and ending movies.
- The patcher for Windows (window and command line): checks the disc, builds an English ISO or CSO, and takes custom translation edits.

## Credits
- **Translation, review and tools:** the boku4-tl project, with Claude (Anthropic) drafting and reviewing under the project's style guide and the owner's rulings.
- **Hand-drawn sign layers:** the project owner.
- **Fonts on textures:** Dosis, Knewave, Nunito and Patrick Hand, under the SIL Open Font License 1.1 (see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)).
- **Staff name readings** in the credit captions were checked against MobyGames.
- **Tools that made this possible:** PPSSPP and its debugger, armips, pspdecrypt by John-K, vgmstream, faster-whisper, capstone and 7-Zip.
- *Boku no Natsuyasumi 4* is by Millennium Kitchen and Sony Computer Entertainment. This is an unofficial fan project, not affiliated with or endorsed by them.
