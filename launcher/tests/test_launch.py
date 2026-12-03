from pathlib import Path

import pytest
from conftest import NATIVE, write_package

from lanbox import instance, launch
from lanbox.configure import ConfigureError, StartCancelled
from lanbox.manifest import load


def make_game(packages, tmp_path, template='name "$player_name"\nrate $refresh\n', **overrides):
    template_file = tmp_path / "user.cfg"
    template_file.write_text(template)
    overrides.setdefault(
        "configs", [{"template": str(template_file), "target": "cfg/user.cfg", "root": "instance"}]
    )
    package = write_package(packages, **overrides)
    return load(package / "game.json")


def test_configs_are_rendered_with_player_and_display(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path)

    launch.prepare(game, player, NATIVE, locations)

    config = locations.instances / "test" / "cfg" / "user.cfg"
    assert config.read_text() == 'name "Bene"\nrate 144\n'


def test_configs_can_target_the_home_directory(packages, tmp_path, locations, player):
    configs = [{"template": str(tmp_path / "user.cfg"), "target": ".game/user.cfg", "root": "home"}]
    game = make_game(packages, tmp_path, configs=configs)

    launch.prepare(game, player, NATIVE, locations)

    assert (locations.home / ".game" / "user.cfg").is_file()


def test_unknown_template_variable_is_an_error(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, template="$nickname\n")

    with pytest.raises(ConfigureError, match="nickname"):
        launch.prepare(game, player, NATIVE, locations)


def test_command_and_env_are_rendered(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, env={"WINEPREFIX": "$instance/prefix"})

    prepared = launch.prepare(game, player, NATIVE, locations)

    instance = locations.instances / "test"
    assert prepared.command == ["/bin/game", "-width", "1024", "+name", "Bene"]
    assert prepared.env == {"WINEPREFIX": f"{instance}/prefix"}
    assert prepared.cwd == instance


def test_game_can_start_in_another_directory(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, directory="/nix/store/engine/lib")

    assert launch.prepare(game, player, NATIVE, locations).cwd == Path("/nix/store/engine/lib")


def test_gamescope_scales_game_resolution_to_native(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, gamescope=True)

    command = launch.prepare(game, player, NATIVE, locations).command

    separator = command.index("--")
    assert command[:separator] == [
        "gamescope", "-W", "2560", "-H", "1440", "-w", "1024", "-h", "768", "-r", "144", "-f",
    ]  # fmt: skip
    assert command[separator + 1] == "/bin/game"


def test_native_resolution_renders_at_display_size(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, resolution=None)

    command = launch.prepare(game, player, NATIVE, locations).command

    assert command[2] == "2560"


def store_package(tmp_path, name, text):
    """A package like mkGame's install: a directory of links to files elsewhere."""
    real = tmp_path / f"{name}-files"
    real.mkdir()
    (real / "game.exe").write_text(text)
    (real / "game.exe").chmod(0o444)
    package = tmp_path / name
    package.mkdir()
    (package / "game.exe").symlink_to(real / "game.exe")
    return package


def test_install_is_a_writable_copy_with_configs(packages, tmp_path, locations, player):
    configs = [{"template": str(tmp_path / "user.cfg"), "target": "user.cfg", "root": "install"}]
    install = store_package(tmp_path, "v1", "v1")
    game = make_game(packages, tmp_path, install=str(install), configs=configs)

    launch.prepare(game, player, NATIVE, locations)

    copy = locations.instances / "test" / "install"
    assert not (copy / "game.exe").is_symlink()
    assert (copy / "game.exe").read_text() == "v1"
    (copy / "game.exe").write_text("changed by the game")
    assert (copy / "user.cfg").read_text().startswith('name "Bene"')


def test_install_is_kept_until_the_package_changes(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, install=str(store_package(tmp_path, "v1", "v1")))
    launch.prepare(game, player, NATIVE, locations)
    copy = locations.instances / "test" / "install" / "game.exe"
    copy.write_text("saved")

    launch.prepare(game, player, NATIVE, locations)
    assert copy.read_text() == "saved"

    newer_install = str(store_package(tmp_path, "v2", "v2"))
    newer = make_game(tmp_path / "newer-packages", tmp_path, install=newer_install)
    launch.prepare(newer, player, NATIVE, locations)
    assert copy.read_text() == "v2"


def test_configure_hook_gets_variables(packages, tmp_path, locations, player):
    hook = tmp_path / "configure"
    hook.write_text('#!/bin/sh\necho "$LANBOX_PLAYER_NAME $LANBOX_WIDTH" > hook.out\n')
    hook.chmod(0o755)
    game = make_game(packages, tmp_path, configure=str(hook))

    launch.prepare(game, player, NATIVE, locations)

    assert (locations.instances / "test" / "hook.out").read_text() == "Bene 1024\n"


def game_script(tmp_path, body):
    script = tmp_path / "game.sh"
    script.write_text(f"#!/bin/sh\n{body}\n")
    script.chmod(0o755)
    return [str(script), "-width", "$width", "+name", "$player_name"]


def test_run_logs_command_and_game_output(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, command=game_script(tmp_path, 'echo "started as $4"'))

    log = launch.run(game, player, NATIVE, locations)

    text = log.read_text()
    assert log.parent == locations.log_dir
    assert log.name.startswith("test-")
    assert "# command: " in text
    assert "started as Bene\n" in text
    assert text.endswith("# exit code: 0\n")


def test_game_cannot_run_twice(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, command=game_script(tmp_path, "true"))

    with instance.lock(locations.instances / "test"):
        with pytest.raises(launch.LaunchError, match="already running"):
            launch.run(game, player, NATIVE, locations)

    launch.run(game, player, NATIVE, locations)


def test_failing_game_reports_its_log(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, command=game_script(tmp_path, "exit 3"))

    with pytest.raises(launch.LaunchError, match="code 3"):
        launch.run(game, player, NATIVE, locations)


def test_gamescope_draws_the_fps_counter(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, gamescope=True, fps_counter=True)

    command = launch.prepare(game, player, NATIVE, locations).command

    assert "--mangoapp" in command[: command.index("--")]


def test_gamescope_grabs_the_cursor(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, gamescope=True, grab_cursor=True)

    command = launch.prepare(game, player, NATIVE, locations).command

    assert command.index("--force-grab-cursor") < command.index("--")


def test_no_fps_counter_by_default(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, gamescope=True)

    assert "--mangoapp" not in launch.prepare(game, player, NATIVE, locations).command


def test_gamescope_runs_on_the_gpu_that_drives_the_display(packages, tmp_path, locations, player, monkeypatch):
    monkeypatch.setattr(launch.gpu, "display_gpu", lambda output: "1002:150e")
    game = make_game(packages, tmp_path, gamescope=True)

    command = launch.prepare(game, player, NATIVE, locations).command

    assert command[command.index("--prefer-vk-device") + 1] == "1002:150e"
    assert command.index("--prefer-vk-device") < command.index("--")


def test_gamescope_picks_no_gpu_when_the_display_gpu_is_unknown(packages, tmp_path, locations, player, monkeypatch):
    monkeypatch.setattr(launch.gpu, "display_gpu", lambda output: None)
    game = make_game(packages, tmp_path, gamescope=True)

    assert "--prefer-vk-device" not in launch.prepare(game, player, NATIVE, locations).command


def test_setting_turns_gamescope_on_for_a_game_without_it(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, gamescope=False)

    command = launch.prepare(game, player, NATIVE, locations, use_gamescope=True).command

    assert command[0] == "gamescope"


def test_setting_turns_gamescope_off_for_a_game_with_it(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, gamescope=True)

    command = launch.prepare(game, player, NATIVE, locations, use_gamescope=False).command

    assert command[0] != "gamescope"


def test_game_decides_without_a_setting(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, gamescope=True)

    assert launch.prepare(game, player, NATIVE, locations).command[0] == "gamescope"


def make_entry(tmp_path, prepare_script=None, **overrides):
    prepare = None
    if prepare_script is not None:
        prepare = tmp_path / "prepare"
        prepare.write_text(prepare_script)
        prepare.chmod(0o755)
    entry = {"id": "host", "name": "Host", "icon": None, "env": {}, "prepare": str(prepare) if prepare else None}
    return {**entry, **overrides}


def test_entry_adds_its_env_and_runs_its_prepare_script(packages, tmp_path, locations, player):
    script = '#!/bin/sh\necho "$LANBOX_PLAYER_NAME" > prepared.out\n'
    entry = make_entry(tmp_path, script, env={"HOST": "$instance/host", "WINEPREFIX": "other"})
    game = make_game(packages, tmp_path, env={"WINEPREFIX": "$instance/prefix"}, entries=[entry])

    prepared = launch.prepare(game, player, NATIVE, locations, started_from=launch.entry(game, "host"))

    instance = locations.instances / "test"
    assert prepared.env == {"WINEPREFIX": "other", "HOST": f"{instance}/host"}
    assert (instance / "prepared.out").read_text() == "Bene\n"


def test_failing_prepare_script_cancels_the_start(packages, tmp_path, locations, player):
    game = make_game(packages, tmp_path, entries=[make_entry(tmp_path, "#!/bin/sh\nexit 1\n")])

    with pytest.raises(StartCancelled):
        launch.prepare(game, player, NATIVE, locations, started_from=launch.entry(game, "host"))


def test_game_without_the_entry_cannot_start_from_it(packages, tmp_path):
    game = make_game(packages, tmp_path)

    with pytest.raises(launch.LaunchError, match="no entry 'host'"):
        launch.entry(game, "host")
