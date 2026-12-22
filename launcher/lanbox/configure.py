"""Prepares a game for the player and the display before each launch: renders its config
templates, command and environment, then runs its optional configure hook."""

import os
import subprocess
from pathlib import Path
from string import Template

from .display import Mode
from .manifest import Entry, Game
from .profile import Profile

HOOK_ENV_PREFIX = "LANBOX_"


class ConfigureError(Exception):
    pass


class StartCancelled(Exception):
    """An entry's prepare script cancelled the start, e.g. its dialog was closed."""


def variables(game: Game, profile: Profile, native: Mode, roots: dict[str, Path]) -> dict[str, str]:
    """What templates may use, e.g. $player_name or $instance. width and height are the
    resolution the game renders at; gamescope, if on, scales it to the native one."""
    resolution = game.resolution or native
    values = {
        "player_name": profile.player_name,
        "width": resolution.width,
        "height": resolution.height,
        "native_width": native.width,
        "native_height": native.height,
        "refresh": native.refresh,
        **roots,
    }
    return {key: str(value) for key, value in values.items()}


def render(text: str, values: dict[str, str], where: str) -> str:
    try:
        return Template(text).substitute(values)
    except (KeyError, ValueError) as error:
        raise ConfigureError(f"{where}: unknown or malformed variable {error}") from None


def render_command(game: Game, values: dict[str, str]) -> list[str]:
    return [render(arg, values, f"{game.id} command") for arg in game.command]


def render_env(game: Game, values: dict[str, str], entry: Entry | None = None) -> dict[str, str]:
    """The game's environment, and that of the entry it is started from."""
    env = {key: render(value, values, f"{game.id} env {key}") for key, value in game.env.items()}
    if entry is not None:
        where = f"{game.id} entry {entry.id} env"
        env.update({key: render(value, values, f"{where} {key}") for key, value in entry.env.items()})
    return env


def write_configs(game: Game, values: dict[str, str], roots: dict[str, Path]) -> list[Path]:
    """Render every config template of the game; roots maps each config root name to
    its directory. Returns the written files."""
    written = []
    for config in game.configs:
        target = roots[config.root] / config.target
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render(config.template.read_text(), values, str(config.template)))
        written.append(target)
    return written


def _hook_env(values: dict[str, str]) -> dict[str, str]:
    env = dict(os.environ)
    for key, value in values.items():
        env[HOOK_ENV_PREFIX + key.upper()] = value
    return env


def run_hook(game: Game, values: dict[str, str], cwd: Path) -> None:
    """Run the game's configure hook with the template variables as LANBOX_* environment
    variables, e.g. LANBOX_PLAYER_NAME, LANBOX_INSTANCE."""
    if game.configure_hook is None:
        return
    result = subprocess.run([game.configure_hook], cwd=cwd, env=_hook_env(values), check=False)
    if result.returncode != 0:
        raise ConfigureError(f"{game.configure_hook} failed with exit code {result.returncode}")


def run_prepare(entry: Entry, values: dict[str, str], cwd: Path) -> None:
    """Run the prepare script of the entry the game is started from, with the same
    environment as the configure hook. It may show dialogs; a nonzero exit cancels the
    start without an error, as the script tells the player itself what went wrong."""
    if entry.prepare is None:
        return
    result = subprocess.run([entry.prepare], cwd=cwd, env=_hook_env(values), check=False)
    if result.returncode != 0:
        raise StartCancelled()
