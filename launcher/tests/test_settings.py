from lanbox import settings


def test_defaults_leave_gamescope_to_the_game(tmp_path):
    assert settings.load(tmp_path / "settings.toml") == settings.Settings(gamescope=None)


def test_gamescope_choice_survives_saving(tmp_path):
    path = tmp_path / "config" / "settings.toml"

    settings.save(path, settings.Settings(gamescope=True))
    assert settings.load(path).gamescope is True

    settings.save(path, settings.Settings(gamescope=False))
    assert settings.load(path).gamescope is False


def test_unusable_value_is_ignored(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text('gamescope = "yes"\n')

    assert settings.load(path).gamescope is None
