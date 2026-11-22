# TECHNICAL

## Layout
```
boku-psp4/
  src/boku4/      CLI (cli.py) and library: doctor.py, audit.py, later the formats and the build
  asm/            armips patches (our bytes only)
  translation/en/ translation TSVs (S07+)
  textures/en/    texture specs and our own PNGs (S12+)
  font/           our Latin font (S06)
  research/       reverse-engineering notes
  tools/          dev helpers (PPSSPP harness, S01+)
  tests/          pytest; rules in .claude/rules/tests.md
  docs/           contributor docs (testing-learnings.md, adding-a-language.md later)
  .githooks/      pre-commit (audit --staged), pre-push (publishing ban)
  local.example.toml   template for the gitignored local.toml (tool and ISO paths)
  audit-allow.txt      binary allowlist for the audit
  audit-cjk-allow.txt  CJK allowlist (empty by design)
```
Gitignored: `disc/` (imported disc files), `work/` (scratch and caches), `build/`, `release/`, `local.toml`, `CLAUDE.local.md`, `.claude/settings.local.json`, disc images, ELF/PRX/BIN files.

## Status
| Area | State | Sprint |
|---|---|---|
| Repo, guardrails, `doctor`, `audit --staged` | done | S00 |
| PPSSPP 1.20.4 portable, armips, pspdecrypt, vgmstream | installed (local) | S00 |
| WSL2 and mutmut | pending: owner deferred (D-003) | T1 |
| Disc-match check in the audit (64-byte runs) | pending: needs `disc/` | S01 |
| Import, containers, null build | not started | S01 |
| All other verbs | stubs ("not implemented (Sxx)") | S01–S16 |

## Build
Requirements: Python 3.12+ and [uv](https://docs.astral.sh/uv/).
```
uv sync                       # create .venv with dev deps
cp local.example.toml local.toml   # then edit the paths
uv run boku4 doctor           # check tools and the ISO
uv run pytest -q
```
One-time git setup in a fresh clone: `git config core.hooksPath .githooks`.

### External tools (run as separate programs; never vendored)
| Tool | Version | License | Used for |
|---|---|---|---|
| PPSSPP | 1.20.4 | GPLv2+ | test harness (WebSocket debugger), EBOOT/PRX dumps |
| armips | 0.11.0 | MIT | assembling `asm/` patches |
| pspdecrypt | 1.0 | GPLv3 | EBOOT decryption (dev and patcher) |
| vgmstream-cli | r2168 | ISC-style | decoding SGXD voice (S14) |
| 7-Zip | 26.01 | LGPL | archive handling |

### PPSSPP configuration (portable)
- Portable mode means **no** `installed.txt` next to the exe. With that file present, PPSSPP uses Documents instead. The memstick is `<exe dir>/memstick/`.
- `memstick/PSP/SYSTEM/ppsspp.ini`, section `[General]` (key names checked against v1.20.4 `Core/Config.cpp`):
  - `RemoteDebuggerOnStartup = True`
  - `RemoteISOPort = 45333`: the web server and the WebSocket debugger share this port (`ws://127.0.0.1:45333/debugger`).
  - `DumpFileTypes = 3`: bitmask `DumpFileType` (EBOOT = 1, PRX = 2). It replaced the old `DumpDecryptedEboot` boolean.
  - `CheckForNewVersion = False`
- Side effect: while the web server runs, PPSSPP reports its LAN IP and port to `report.ppsspp.org` about every 9 minutes (`Core/WebServer.cpp`, `RegisterServer`). No setting turns this off.
