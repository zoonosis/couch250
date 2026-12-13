"""Per-game Kyty settings: profile store and materialization tests."""

import os

import pytest

from app import kyty_games

TITLE = "PPSA00000"


def configure(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    return tmp_path


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def read(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def test_paths_follow_xdg_config_home(tmp_path, monkeypatch):
    config = configure(tmp_path, monkeypatch)
    assert kyty_games.kyty_config_dir() == str(config / "KytyPS5-Native")
    assert kyty_games.profile_path(TITLE) == str(
        config / "couch250" / "kyty-games" / (TITLE + ".json")
    )


def test_profile_round_trip(tmp_path, monkeypatch):
    config = configure(tmp_path, monkeypatch)
    settings = kyty_games.GameSettings(
        upscaler="hlx_fsr4",
        vblank="120",
        gamescope_render="1280x720",
        gamescope_output="2560x1440",
        extra_env=["KYTY_ONE_OFF=1"],
    )
    kyty_games.save(TITLE, settings)
    loaded = kyty_games.load(TITLE)
    assert loaded is not None
    assert loaded.upscaler == "hlx_fsr4"
    assert loaded.vblank == "120"
    assert loaded.gamescope_render == "1280x720"
    assert loaded.gamescope_output == "2560x1440"
    assert loaded.extra_env == ["KYTY_ONE_OFF=1"]


def test_no_profile_means_no_changes(tmp_path, monkeypatch):
    config = configure(tmp_path, monkeypatch)
    env = kyty_games.env_path(TITLE)
    write(env, "KYTY_UPSCALER=game\n")
    assert kyty_games.materialize(TITLE) is None
    assert read(env) == "KYTY_UPSCALER=game\n"


def test_materialize_merges_env_and_keeps_unmanaged_lines(tmp_path, monkeypatch):
    config = configure(tmp_path, monkeypatch)
    env = kyty_games.env_path(TITLE)
    write(env, "# hand written\nKYTY_NATIVE_GPU_VA_DEFER=0\nKYTY_UPSCALER=game\n")
    kyty_games.save(
        TITLE, kyty_games.GameSettings(upscaler="hlx_fsr4", extra_env=["MY_FLAG=2"])
    )
    kyty_games.materialize(TITLE)
    text = read(env)
    assert "# hand written" in text
    assert "KYTY_NATIVE_GPU_VA_DEFER=0" in text
    assert "KYTY_UPSCALER=hlx_fsr4" in text
    assert "KYTY_UPSCALER=game" not in text
    assert "MY_FLAG=2" in text
    assert kyty_games.BLOCK_BEGIN in text


def test_materialize_replaces_previous_block(tmp_path, monkeypatch):
    config = configure(tmp_path, monkeypatch)
    kyty_games.save(TITLE, kyty_games.GameSettings(upscaler="game"))
    kyty_games.materialize(TITLE)
    kyty_games.save(TITLE, kyty_games.GameSettings(upscaler="hlx_fsr4"))
    kyty_games.materialize(TITLE)
    text = read(kyty_games.env_path(TITLE))
    assert text.count(kyty_games.BLOCK_BEGIN) == 1
    assert "KYTY_UPSCALER=hlx_fsr4" in text
    assert "KYTY_UPSCALER=game" not in text


def test_materialize_is_idempotent(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    kyty_games.save(TITLE, kyty_games.GameSettings(upscaler="hlx_fsr4"))
    kyty_games.materialize(TITLE)
    first = read(kyty_games.env_path(TITLE))
    assert kyty_games.materialize(TITLE) is None
    assert read(kyty_games.env_path(TITLE)) == first


def test_materialize_writes_side_files_and_backup(tmp_path, monkeypatch):
    config = configure(tmp_path, monkeypatch)
    present = kyty_games.present_mode_path(TITLE)
    write(present, "Fifo\n")
    kyty_games.save(
        TITLE,
        kyty_games.GameSettings(
            present_mode="Immediate", vblank="120", audio_channels="6"
        ),
    )
    backup = kyty_games.materialize(TITLE)
    assert read(present) == "Immediate\n"
    assert read(kyty_games.vblank_path(TITLE)) == "120\n"
    assert read(kyty_games.audio_path(TITLE)) == "6\n"
    assert backup is not None
    assert os.path.isfile(os.path.join(backup, "present-mode-" + TITLE))


def test_defaults_remove_side_files(tmp_path, monkeypatch):
    config = configure(tmp_path, monkeypatch)
    for path in (
        kyty_games.present_mode_path(TITLE),
        kyty_games.vblank_path(TITLE),
        kyty_games.audio_path(TITLE),
    ):
        write(path, "x\n")
    kyty_games.save(TITLE, kyty_games.GameSettings())
    kyty_games.materialize(TITLE)
    assert not os.path.exists(kyty_games.present_mode_path(TITLE))
    assert not os.path.exists(kyty_games.vblank_path(TITLE))
    assert not os.path.exists(kyty_games.audio_path(TITLE))


def test_read_current_parses_kyty_files(tmp_path, monkeypatch):
    config = configure(tmp_path, monkeypatch)
    write(
        kyty_games.env_path(TITLE),
        "KYTY_UPSCALER=hlx_fsr4\nKYTY_OTHER=1\n# c\n",
    )
    write(kyty_games.present_mode_path(TITLE), "Fifo\n")
    write(kyty_games.vblank_path(TITLE), "120\n")
    current = kyty_games.read_current(TITLE)
    assert current.upscaler == "hlx_fsr4"
    assert current.present_mode == "Fifo"
    assert current.vblank == "120"
    assert current.extra_env == ["KYTY_OTHER=1"]


def test_read_current_treats_mailbox_as_default(tmp_path, monkeypatch):
    config = configure(tmp_path, monkeypatch)
    write(kyty_games.present_mode_path(TITLE), "Mailbox\n")
    assert kyty_games.read_current(TITLE).present_mode == ""


def test_validate_rejects_bad_values():
    settings = kyty_games.GameSettings(
        vblank="999",
        extra_env=["KYTY_UPSCALER=x", "not an env line"],
    )
    assert len(settings.validate()) == 3


def test_gamescope_resolution_materializes_into_env(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    kyty_games.save(
        TITLE,
        kyty_games.GameSettings(
            gamescope_render="1280x720", gamescope_output="2560x1440"
        ),
    )
    kyty_games.materialize(TITLE)
    text = read(kyty_games.env_path(TITLE))
    assert "BC250_GAMESCOPE_RENDER=1280x720" in text
    assert "BC250_GAMESCOPE_OUTPUT=2560x1440" in text
    current = kyty_games.read_current(TITLE)
    assert current.gamescope_render == "1280x720"
    assert current.gamescope_output == "2560x1440"


def test_validate_rejects_bad_resolution():
    settings = kyty_games.GameSettings(gamescope_render="720p", gamescope_output="x")
    assert len(settings.validate()) == 2
