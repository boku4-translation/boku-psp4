"""Local configuration: gitignored local.toml (template: local.example.toml)."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
# The patcher (boku4.patcher) runs the build in a temporary workspace: BOKU4_HOME holds its disc/, work/,
# build/ and local.toml; BOKU4_ASSETS holds our data (translation/, font/, textures/) from the payload.
HOME = Path(os.environ["BOKU4_HOME"]) if os.environ.get("BOKU4_HOME") else REPO
ASSETS = Path(os.environ["BOKU4_ASSETS"]) if os.environ.get("BOKU4_ASSETS") else REPO
LOCAL_TOML = HOME / "local.toml"
DISC = HOME / "disc"
WORK = HOME / "work"
BUILD = HOME / "build"


class ConfigError(RuntimeError):
    pass


def resolve(p: str) -> Path:
    path = Path(os.path.expandvars(os.path.expanduser(p)))
    return path if path.is_absolute() else (REPO / path).resolve()


def load() -> dict:
    if not LOCAL_TOML.is_file():
        raise ConfigError("local.toml missing: copy local.example.toml to local.toml and edit the paths")
    return tomllib.loads(LOCAL_TOML.read_text(encoding="utf-8"))


def path(section: str, key: str) -> Path:
    cfg = load()
    raw = cfg.get(section, {}).get(key)
    if not raw:
        raise ConfigError(f"{section}.{key} missing in local.toml")
    p = resolve(raw)
    if not p.exists():
        raise ConfigError(f"{section}.{key}: not found: {p}")
    return p


def iso() -> Path:
    return path("disc", "iso")


def ppsspp() -> Path:
    return path("tools", "ppsspp")


def debugger_port() -> int:
    return int(load().get("ppsspp", {}).get("debugger_port", 45333))
