"""Command line interface of the launcher, see `lanbox --help`."""

import argparse
import shlex
import shutil
import sys
from pathlib import Path

from . import dialogs, display, launch, library, manage, paths, profile, settings
from .configure import ConfigureError, StartCancelled
from .display import DisplayError
from .manifest import Game, ManifestError, load_installed
from .profile import Profile

NAME_QUESTION = "Spielername / Player name"
# Where installed games take their space.
STORE_DIR = "/nix/store"
# Commands that ask through desktop dialogs even when started in a terminal, which then
# only shows their progress.
DESKTOP_COMMANDS = {"manage", "gamescope"}

# Expected failures, reported to the player without a traceback.
ERRORS = (
    ConfigureError,
    DisplayError,
    ManifestError,
    launch.LaunchError,
    library.LibraryError,
    ValueError,
)


class Cancelled(Exception):
    pass


def _locations() -> launch.Locations:
    return launch.Locations(instances=paths.instances_dir(), home=Path.home(), log_dir=paths.log_dir())


def _game(game_id: str) -> Game:
    games = load_installed(paths.packages_dir())
    if game_id not in games:
        known = ", ".join(games) or "none"
        raise ValueError(f"Game '{game_id}' is not installed. Installed games: {known}")
    return games[game_id]


def _ask_name(ui, current: str = "") -> Profile:
    """Ask until the player enters a usable name, and store it."""
    while True:
        answer = ui.ask(NAME_QUESTION, current)
        if answer is None:
            raise Cancelled()
        try:
            new = Profile(player_name=profile.validate_name(answer))
        except ValueError as error:
            ui.error(str(error))
            continue
        profile.save(paths.profile_file(), new)
        return new


def _profile(ui) -> Profile:
    """The stored profile; on the first start the player is asked for a name."""
    return profile.load(paths.profile_file()) or _ask_name(ui)


def cmd_list(args, ui) -> None:
    for game in load_installed(paths.packages_dir()).values():
        print(f"{game.id:<12} {game.version:<12} {game.name}")


def cmd_name(args, ui) -> None:
    if args.name is not None:
        profile.save(paths.profile_file(), Profile(profile.validate_name(args.name)))
        return
    current = profile.load(paths.profile_file())
    _ask_name(ui, current.player_name if current else "")


def cmd_configure(args, ui) -> None:
    game = _game(args.game)
    prepared = launch.prepare(
        game,
        _profile(ui),
        display.detect(),
        _locations(),
        settings.load(paths.settings_file()).gamescope,
        launch.entry(game, args.entry),
    )
    print(shlex.join(prepared.command))


def cmd_run(args, ui) -> None:
    game = _game(args.game)
    started_from = launch.entry(game, args.entry)
    try:
        log_path = launch.run(
            game,
            _profile(ui),
            display.detect(),
            _locations(),
            settings.load(paths.settings_file()).gamescope,
            started_from,
        )
    except StartCancelled:
        raise Cancelled() from None
    print(f"Log: {log_path}")


GAMESCOPE_TEXT = (
    "Gamescope ist ein Zusatzprogramm, das Spiele skaliert. Es kann Bildfehler und Ruckeln "
    "verursachen; aus ist meist besser.\n"
    "Gamescope scales games. It can cause tearing and stutter; off is usually better."
)


def cmd_gamescope(args, ui) -> None:
    current = settings.load(paths.settings_file())
    chosen = ui.select(
        GAMESCOPE_TEXT,
        [
            dialogs.Choice("off", "Aus / Off", not current.gamescope),
            dialogs.Choice("on", "An / On", current.gamescope),
        ],
    )
    if chosen is None:
        raise Cancelled()
    settings.save(paths.settings_file(), settings.Settings(gamescope=chosen == "on"))
    ui.info(
        "Gespeichert. Gilt ab dem nächsten Spielstart. / Saved. Applies from the next game start."
    )


def cmd_install(args, ui) -> None:
    library.install(paths.packages_dir(), paths.instances_dir(), args.game, args.store_path)
    library.update_menu(paths.packages_dir(), paths.applications_dir(), paths.desktop_dir())


def _free_space() -> str:
    return manage.size(shutil.disk_usage(STORE_DIR).free)


def cmd_manage(args, ui) -> None:
    url = paths.library_url()
    if url is None:
        raise ValueError("This stick has no game library configured.")
    print("Reading the game library...")
    available = library.fetch_index(url)
    installed = library.installed(paths.packages_dir())
    needed = {
        game_id: library.needed_bytes(url, offered.path)
        for game_id, offered in available.items()
        if game_id not in installed or installed[game_id].path != offered.path
    }
    text = f"Spiele auf diesem Stick / Games on this stick\nFrei / Free: {_free_space()}"
    # As large as still fits a 1366x768 laptop screen with its panel, so a whole
    # library's games show without scrolling.
    chosen = ui.choose(text, manage.choices(available, installed, needed), size="1200x700")
    if chosen is None:
        raise Cancelled()
    changes = manage.changes(available, installed, set(chosen))
    if not changes.install and not changes.remove:
        return

    # Removing first makes room for what is installed next.
    for game_id in changes.remove:
        print(f"Removing {installed[game_id].name}...")
        library.uninstall(paths.packages_dir(), paths.instances_dir(), game_id)
    if changes.remove:
        library.collect_garbage()
    library.update_menu(paths.packages_dir(), paths.applications_dir(), paths.desktop_dir())
    for game_id in changes.install:
        print(f"Installing {available[game_id].name}...")
        library.install(paths.packages_dir(), paths.instances_dir(), game_id, available[game_id].path)
        library.update_menu(paths.packages_dir(), paths.applications_dir(), paths.desktop_dir())
    print(f"Fertig / Done. Frei / Free: {_free_space()}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lanbox", description="LANOS game launcher")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="list the installed games")
    name = commands.add_parser("name", help="change the player name (asks without NAME)")
    name.add_argument("name", nargs="?")
    configure = commands.add_parser("configure", help="render a game's configs, print its command")
    configure.add_argument("game")
    configure.add_argument("--entry", help="as when started from this further menu entry")
    run = commands.add_parser("run", help="configure and start a game")
    run.add_argument("game")
    run.add_argument("--entry", help="start it as this further menu entry of the game does")
    commands.add_parser("manage", help="choose which games of the library are on this stick")
    commands.add_parser("gamescope", help="turn gamescope on or off for all games")
    install = commands.add_parser("install", help="install a game package already on this stick")
    install.add_argument("game")
    install.add_argument("store_path")
    return parser


COMMANDS = {
    "list": cmd_list,
    "name": cmd_name,
    "configure": cmd_configure,
    "run": cmd_run,
    "manage": cmd_manage,
    "gamescope": cmd_gamescope,
    "install": cmd_install,
}


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    ui = dialogs.Desktop() if args.command in DESKTOP_COMMANDS else dialogs.for_this_process()
    try:
        COMMANDS[args.command](args, ui)
    except Cancelled:
        return 1
    except ERRORS as error:
        ui.error(str(error))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
