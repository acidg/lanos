"""Installed games: each package in the Nix store carries a game.json, generated and
type-checked by lanos.lib.mkGame when the package is built."""

import json
from dataclasses import dataclass, field
from pathlib import Path

MANIFEST_NAME = "game.json"
# The game.json layout this launcher understands; mkGame writes the same number.
FORMAT = 1
CONFIG_ROOTS = ("home", "instance", "install")


class ManifestError(Exception):
    pass


@dataclass(frozen=True)
class Resolution:
    width: int
    height: int


@dataclass(frozen=True)
class ConfigFile:
    template: Path
    target: str
    # What target is relative to: the player's home, the game's writable directory on
    # this stick, or the stick's writable copy of the game's files.
    root: str


@dataclass(frozen=True)
class Entry:
    """A further menu entry of a game: the same game, started another way, e.g. hosting
    a network game."""

    id: str
    name: str
    # Path of an image or the name of an icon of the desktop's theme; None for the
    # game's own icon.
    icon: str | None
    # Added to the game's environment, with the same template variables.
    env: dict[str, str]
    # Run before each start from this entry, after the game's configure hook and outside
    # gamescope, e.g. to ask how to start; a nonzero exit cancels the start.
    prepare: Path | None


@dataclass(frozen=True)
class Game:
    id: str
    name: str
    version: str
    command: tuple[str, ...]
    env: dict[str, str]
    # Working directory, a template like the command.
    directory: str
    gamescope: bool
    # gamescope draws MangoHud's frame rate over the game.
    fps_counter: bool
    # gamescope keeps the mouse inside the game.
    grab_cursor: bool
    # None means the display's native resolution.
    resolution: Resolution | None
    configs: tuple[ConfigFile, ...]
    configure_hook: Path | None
    # Game files the stick gets a writable copy of, for games that write next to
    # themselves.
    install: Path | None
    # Image for the menu entry and desktop shortcut, None for the generic game icon.
    icon: Path | None = None
    # Further menu entries, by id.
    entries: dict[str, Entry] = field(default_factory=dict)


def _entry(data: dict) -> Entry:
    return Entry(
        id=data["id"],
        name=data["name"],
        icon=data["icon"],
        env=dict(data["env"]),
        prepare=Path(data["prepare"]) if data["prepare"] else None,
    )


def _parse(data: dict) -> Game:
    if data.get("format") != FORMAT:
        raise ManifestError(f"format {data.get('format')} is not supported, expected {FORMAT}")
    resolution = data["resolution"]
    configs = tuple(
        ConfigFile(Path(config["template"]), config["target"], config["root"])
        for config in data["configs"]
    )
    for config in configs:
        if config.root not in CONFIG_ROOTS:
            raise ManifestError(f"unknown config root '{config.root}'")
    return Game(
        id=data["id"],
        name=data["name"],
        version=data["version"],
        command=tuple(data["command"]),
        env=dict(data["env"]),
        directory=data["directory"],
        gamescope=data["gamescope"],
        # Packages built before these options have neither.
        fps_counter=data.get("fps_counter", False),
        grab_cursor=data.get("grab_cursor", False),
        resolution=Resolution(**resolution) if resolution else None,
        configs=configs,
        configure_hook=Path(data["configure"]) if data["configure"] else None,
        install=Path(data["install"]) if data["install"] else None,
        # Packages built before the option have none.
        icon=Path(data["icon"]) if data.get("icon") else None,
        # Packages built before the option have none.
        entries={entry["id"]: _entry(entry) for entry in data.get("entries", [])},
    )


def load(path: Path) -> Game:
    """Load one game.json."""
    try:
        return _parse(json.loads(path.read_text()))
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ManifestError(f"{path}: {error}") from None


def load_installed(packages: Path) -> dict[str, Game]:
    """The games installed below packages/<id>, keyed and sorted by id."""
    games = [load(path) for path in sorted(packages.glob(f"*/{MANIFEST_NAME}"))]
    return {game.id: game for game in games}
