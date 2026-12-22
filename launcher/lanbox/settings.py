"""Settings of the player's stick that are not part of the profile."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

import tomli_w


@dataclass(frozen=True)
class Settings:
    # Whether every game runs inside gamescope.
    gamescope: bool = False


def load(path: Path) -> Settings:
    """The stored settings; the defaults before the player has changed any."""
    if not path.is_file():
        return Settings()
    gamescope = tomllib.loads(path.read_text()).get("gamescope")
    return Settings(gamescope=gamescope if isinstance(gamescope, bool) else False)


def save(path: Path, settings: Settings) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(tomli_w.dumps({"gamescope": settings.gamescope}))
