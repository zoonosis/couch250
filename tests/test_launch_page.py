"""Launch page, launcher process and chord-settings tests."""

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from app import libpath  # noqa: F401

PyQt6 = pytest.importorskip("PyQt6")

from PyQt6.QtCore import QEventLoop, QTimer, Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication, QDialog, QScrollArea  # noqa: E402

from app import kyty_games, launchers  # noqa: E402
from app.controller import Controller  # noqa: E402
from app.settings import Settings  # noqa: E402
from app.singleinstance import SingleInstance  # noqa: E402

from app.ui.game_picker import (  # noqa: E402
    Game,
    GamePickerDialog,
    discover_games,
    game_label,
)
from app.ui.kyty_settings import GameSettingsDialog  # noqa: E402
from app.ui.launch_page import LaunchPage  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.settings_page import SettingsPage  # noqa: E402
from common import status as status_mod  # noqa: E402


@pytest.fixture(scope="module")
def qt_app():
    application = QApplication.instance() or QApplication([])
    yield application


def test_launch_page_has_all_cards(qt_app):
    page = LaunchPage()
    try:
        assert set(page.cards) == {
            "faugus",
            "steam",
            "heroic",
            "epic",
            "lichii",
            "kyty",
        }
        assert set(page.system_cards) == {"exit", "shutdown"}
        assert not hasattr(page, "launchRequested")
        assert not hasattr(page, "closeRequested")
    finally:
        page.close()


def test_kyty_is_unavailable_when_not_installed(qt_app, monkeypatch):
    page = LaunchPage()
    try:
        monkeypatch.setattr(
            launchers,
            "installed",
            lambda launcher: launcher.id != "kyty",
        )
        monkeypatch.setattr(launchers, "running_ids", lambda: set())
        page.refresh_running()
        card = page.cards["kyty"]
        assert card.badge.text() == "NOT INSTALLED"
        assert card.action_button.text() == "Unavailable"
        assert card.action_button.isEnabled() is False
    finally:
        page.close()


def test_running_state_changes_the_button(qt_app, monkeypatch):
    page = LaunchPage()
    try:
        monkeypatch.setattr(launchers, "installed", lambda launcher: True)
        monkeypatch.setattr(launchers, "running_ids", lambda: {"steam"})
        page.refresh_running()
        card = page.cards["steam"]
        assert card.badge.text() == "RUNNING"
        assert card.action_button.text() == "Close"
        assert card.action_button.isEnabled() is True
    finally:
        page.close()


def test_card_actions_call_launchers_directly(qt_app, monkeypatch):
    page = LaunchPage()
    try:
        monkeypatch.setattr(launchers, "installed", lambda launcher: True)
        calls = []
        monkeypatch.setattr(
            launchers,
            "launch",
            lambda launcher_id: (calls.append(("launch", launcher_id)) or (True, "ok")),
        )
        monkeypatch.setattr(
            launchers,
            "close",
            lambda launcher_id: (calls.append(("close", launcher_id)) or (True, "ok")),
        )
        card = page.cards["faugus"]
        card.set_runtime(False, True)
        card.action_button.click()
        card.set_runtime(True, True)
        card.action_button.click()
        assert calls == [("launch", "faugus"), ("close", "faugus")]
    finally:
        page.close()


def test_system_cards_emit_page_signals(qt_app):
    page = LaunchPage()
    try:
        exits = []
        shutdowns = []
        page.exitRequested.connect(lambda: exits.append(True))
        page.shutdownRequested.connect(lambda: shutdowns.append(True))
        page.system_cards["exit"].action_button.click()
        page.system_cards["shutdown"].action_button.click()
        assert exits == [True]
        assert shutdowns == [True]
    finally:
        page.close()


def test_focus_groups_skip_disabled_cards(qt_app, monkeypatch):
    page = LaunchPage()
    try:
        monkeypatch.setattr(
            launchers,
            "installed",
            lambda launcher: launcher.id != "kyty",
        )
        monkeypatch.setattr(launchers, "running_ids", lambda: set())
        page.refresh_running()
        page.show()
        qt_app.processEvents()
        groups = page.focus_groups()
        assert [page.cards["faugus"].action_button] in groups
        assert [page.cards["kyty"].action_button] not in groups
        assert [page.system_cards["exit"].action_button] in groups
    finally:
        page.close()


def test_launch_page_spatial_navigation(qt_app, tmp_path, monkeypatch):
    settings = Settings(path=str(tmp_path / "settings.json"))
    controller = Controller()
    window = MainWindow(controller, settings)
    try:
        monkeypatch.setattr(launchers, "installed", lambda launcher: True)
        monkeypatch.setattr(launchers, "running_ids", lambda: set())
        window.launch_page.refresh_running()
        window.show()
        qt_app.processEvents()
        window.ensure_focus()
        qt_app.processEvents()

        assert window.stack.currentIndex() == window.page_index("launch")
        assert QApplication.focusWidget() is window.launch_page.cards["faugus"].action_button
        window.handle_navigate("right")
        qt_app.processEvents()
        assert QApplication.focusWidget() is window.launch_page.cards["steam"].action_button
        window.handle_navigate("down")
        qt_app.processEvents()
        assert QApplication.focusWidget() is window.launch_page.cards["epic"].action_button
    finally:
        window.close()


def test_show_page_resets_nav_position(qt_app, tmp_path):
    settings = Settings(path=str(tmp_path / "settings.json"))
    controller = Controller()
    window = MainWindow(controller, settings)
    try:
        window._nav_pos = (5, 0)
        window.show_page(window.page_index("profiles"))
        assert window._nav_pos is None
    finally:
        window.close()


def test_parse_page_argument():
    from app.main import parse_args

    assert parse_args(["--page=launch"])["page"] == "launch"
    assert parse_args(["--page", "launch"])["page"] == "launch"
    assert parse_args(["--page=nope"])["page"] == "nope"


def test_single_instance_forwards_page(qt_app):
    name = "couch250-test-page-%d" % os.getpid()
    server = SingleInstance(name=name)
    assert server.try_acquire() is True
    received = []
    loop = QEventLoop()

    def on_show(token, page):
        received.append((token, page))
        loop.quit()

    server.showRequested.connect(on_show)
    client = SingleInstance(name=name)
    client.notify_show("tok", "launch")
    QTimer.singleShot(1000, loop.quit)
    loop.exec()
    assert received == [("tok", "launch")]


def test_launcher_children_are_pruned(qt_app, monkeypatch):
    class Finished:
        def poll(self):
            return 0

    monkeypatch.setattr(launchers, "_CHILDREN", [Finished()])
    monkeypatch.setattr(status_mod, "scan_running_apps", lambda: [])
    assert launchers.running_ids() == set()
    assert launchers._CHILDREN == []


def test_launcher_close_uses_process_names(monkeypatch):
    killed = []
    monkeypatch.setattr(
        status_mod,
        "scan_running_apps",
        lambda: [
            {"pid": 101, "name": "faugus-launcher"},
            {"pid": 102, "name": "lichii-steam-sync"},
        ],
    )
    monkeypatch.setattr(
        launchers.os,
        "kill",
        lambda pid, sig: killed.append((pid, sig)),
    )
    ok, message = launchers.close("faugus")
    assert ok is True
    assert "Faugus" in message
    assert killed == [(101, launchers.signal.SIGTERM)]


def test_main_window_persists_launch_layout(qt_app, tmp_path):
    settings = Settings(path=str(tmp_path / "settings.json"))
    window = MainWindow(Controller(), settings)
    try:
        window._set_launch_layout(["kyty", "faugus"], ["steam"])
        assert settings.get("launch_order") == ["kyty", "faugus"]
        assert settings.get("launch_hidden") == ["steam"]
        assert window.launch_page._order[0] == "kyty"
        assert "steam" in window.launch_page._hidden
    finally:
        window.close()


def test_settings_page_hides_and_reorders_launch_items(qt_app, tmp_path):
    settings = Settings(path=str(tmp_path / "settings.json"))
    page = SettingsPage(settings)
    changes = []
    page.launchLayoutChanged.connect(
        lambda order, hidden: changes.append((order, hidden))
    )
    try:
        assert not hasattr(page, "chord_adopt_button")
        assert not hasattr(page, "chord_release_button")
        page._launch_controls["steam"][1].click()
        order, hidden = changes[-1]
        assert order.index("steam") == order.index("faugus") - 1
        page._launch_controls["steam"][0].setChecked(False)
        order, hidden = changes[-1]
        assert "steam" in hidden
        assert page._launch_controls["steam"][0].isChecked() is False
    finally:
        page.close()


def test_launch_page_applies_saved_layout(qt_app, tmp_path):
    settings = Settings(path=str(tmp_path / "settings.json"))
    settings.set(
        "launch_order",
        ["kyty", "exit", "heroic", "steam", "faugus", "lichii", "shutdown"],
    )
    settings.set("launch_hidden", ["heroic"])
    page = LaunchPage(settings)
    try:
        assert page._order[:2] == ["kyty", "exit"]
        assert page.cards["heroic"].isHidden() is True
        assert page.cards["kyty"].isHidden() is False
        positions = {}
        for index in range(page.grid.count()):
            widget = page.grid.itemAt(index).widget()
            positions[widget] = page.grid.getItemPosition(index)[:2]
        assert positions[page.cards["kyty"]] == (0, 0)
        assert positions[page.system_cards["exit"]] == (0, 1)
        assert page.cards["heroic"] not in positions
    finally:
        page.close()


def test_status_proc_state_and_heroic_pattern(monkeypatch):
    monkeypatch.setattr(status_mod, "read_text", lambda path: "123 (steam) Z 1 2 3")
    assert status_mod._proc_state(123) == "Z"
    assert "heroic*" in status_mod.LAUNCHER_PATTERNS
    assert "EpicGamesLaunch*" in status_mod.LAUNCHER_PATTERNS


def _epic_appimage(home, name="EpicGamesLauncher-x86_64-test.AppImage", mtime=None):
    desktop = home / "Desktop"
    desktop.mkdir(parents=True, exist_ok=True)
    path = desktop / name
    path.write_bytes(b"appimage")
    path.chmod(0o755)
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def test_epic_appimage_autodetect_picks_newest(tmp_path, monkeypatch):
    launcher = launchers.get_launcher("epic")
    monkeypatch.setenv("HOME", str(tmp_path))
    launchers.set_appimage_path("epic", "")
    old = _epic_appimage(tmp_path, "EpicGamesLauncher-old.AppImage", mtime=1000)
    new = _epic_appimage(tmp_path, "EpicGamesLauncher-new.AppImage", mtime=2000)
    assert launchers.appimage_path("epic") == str(new)
    assert launchers.installed(launcher) is True
    old.unlink()
    new.unlink()
    assert launchers.installed(launcher) is False


def test_epic_appimage_explicit_override(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    chosen = _epic_appimage(tmp_path, "EpicGamesLauncher-chosen.AppImage")
    _epic_appimage(tmp_path, "EpicGamesLauncher-other.AppImage")
    launchers.set_appimage_path("epic", str(chosen))
    try:
        assert launchers.appimage_path("epic") == str(chosen)
        launchers.set_appimage_path("epic", str(tmp_path / "gone.AppImage"))
        assert launchers.appimage_path("epic") is None
    finally:
        launchers.set_appimage_path("epic", "")


def test_epic_launch_spawns_the_appimage(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    appimage = _epic_appimage(tmp_path)
    spawned = []
    monkeypatch.setattr(launchers, "_spawn", lambda argv, env=None: spawned.append((argv, env)))
    launchers.set_appimage_path("epic", "")
    try:
        ok, _message = launchers.launch("epic")
        assert ok is True
        assert spawned[0][0] == [str(appimage)]
    finally:
        launchers.set_appimage_path("epic", "")


def test_epic_running_detection_uses_truncated_comm(monkeypatch):
    monkeypatch.setattr(
        status_mod,
        "scan_running_apps",
        lambda: [{"pid": 555, "name": "EpicGamesLaunch"}],
    )
    assert "epic" in launchers.running_ids()


def test_epic_card_can_be_hidden(qt_app, tmp_path):
    settings = Settings(path=str(tmp_path / "settings.json"))
    settings.set("launch_hidden", ["epic"])
    page = LaunchPage(settings)
    try:
        assert page.cards["epic"].isHidden() is True
        assert page.cards["heroic"].isHidden() is False
    finally:
        page.close()


def test_epic_appimage_setting_roundtrip(tmp_path):
    path = str(tmp_path / "settings.json")
    Settings(path=path).set("epic_appimage", "/tmp/EpicGamesLauncher.AppImage")
    assert Settings(path=path).get("epic_appimage") == "/tmp/EpicGamesLauncher.AppImage"


def test_saved_launch_order_gains_epic_after_heroic(tmp_path):
    import json

    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps({"launch_order": ["faugus", "steam", "heroic", "exit", "shutdown"]}),
        encoding="utf-8",
    )
    order = Settings(path=str(path)).get("launch_order")
    assert order == ["faugus", "steam", "heroic", "epic", "exit", "shutdown"]


def test_kyty_running_detection_ignores_session_launcher(monkeypatch):
    monkeypatch.setattr(
        status_mod,
        "scan_running_apps",
        lambda: [{"pid": 741, "name": "kyty-lodhw"}],
    )
    assert launchers.running_ids() == set()

    monkeypatch.setattr(
        status_mod,
        "scan_running_apps",
        lambda: [{"pid": 900, "name": "kyty_emulator"}],
    )
    assert launchers.running_ids() == set()


def test_kyty_card_uses_session():
    assert launchers.get_launcher("kyty").session_template == "kyty-game@.service"


def test_installed_session_launcher(monkeypatch):
    launcher = launchers.get_launcher("kyty")
    monkeypatch.setattr(launchers.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(launchers.os.path, "isfile", lambda path: True)
    assert launchers.installed(launcher) is True
    monkeypatch.setattr(launchers.shutil, "which", lambda name: None)
    assert launchers.installed(launcher) is False


def test_session_launcher_guards_process_actions(monkeypatch):
    monkeypatch.setattr(
        launchers, "_spawn", lambda argv: pytest.fail("spawn must not be called")
    )
    assert launchers.launch("kyty")[0] is False
    assert launchers.close("kyty")[0] is False


def test_discover_games(tmp_path):
    good = tmp_path / "PPSA00000-app0"
    (good / "sce_sys").mkdir(parents=True)
    (good / "eboot.bin").write_bytes(b"x")
    (good / "sce_sys" / "param.json").write_text(
        '{"localizedParameters": {"en-US": {"titleName": "Test Game"}}}',
        encoding="utf-8",
    )
    no_param = tmp_path / "PPSA00002-app0"
    no_param.mkdir()
    (no_param / "eboot.bin").write_bytes(b"x")
    missing_eboot = tmp_path / "PPSA00001-app0"
    missing_eboot.mkdir()
    invalid_id = tmp_path / "test-app0"
    invalid_id.mkdir()
    (invalid_id / "eboot.bin").write_bytes(b"x")

    games = discover_games(str(tmp_path))
    assert [(game.title_id, game.name) for game in games] == [
        ("PPSA00000", "Test Game"),
        ("PPSA00002", "PPSA00002"),
    ]


def test_discover_games_reads_folders_without_app0_suffix(tmp_path):
    folder = tmp_path / "PPSA07631 SAROS (01.005.002)"
    (folder / "sce_sys").mkdir(parents=True)
    (folder / "eboot.bin").write_bytes(b"x")
    (folder / "sce_sys" / "param.json").write_text(
        '{"titleId": "PPSA07631", "localizedParameters": {"en-US": {"titleName": "SAROS"}}}',
        encoding="utf-8",
    )

    games = discover_games(str(tmp_path))
    assert [(game.title_id, game.name, game.zar) for game in games] == [
        ("PPSA07631", "SAROS", False)
    ]


def test_discover_games_prefers_zar_for_the_same_title(tmp_path, monkeypatch):
    from app.ui import game_picker
    from app.zarfs import ZarGameInfo

    folder = tmp_path / "PPSA07631 SAROS (01.005.002)"
    (folder / "sce_sys").mkdir(parents=True)
    (folder / "eboot.bin").write_bytes(b"x")
    (folder / "sce_sys" / "param.json").write_text(
        '{"titleId": "PPSA07631", "localizedParameters": {"en-US": {"titleName": "SAROS"}}}',
        encoding="utf-8",
    )
    zar = tmp_path / "PPSA07631 SAROS (01.005.002).zar"
    zar.write_bytes(b"x")
    monkeypatch.setattr(
        game_picker,
        "zar_game_info",
        lambda path: ZarGameInfo(
            {
                "titleId": "PPSA07631",
                "localizedParameters": {"en-US": {"titleName": "SAROS"}},
            },
            True,
            b"cover-bytes",
        ),
    )

    games = discover_games(str(tmp_path))
    assert [(game.title_id, game.name, game.zar) for game in games] == [
        ("PPSA07631", "SAROS", True)
    ]
    assert games[0].folder == str(zar)
    assert games[0].cover == b"cover-bytes"


def test_discover_games_skips_zar_without_eboot(tmp_path, monkeypatch):
    from app.ui import game_picker
    from app.zarfs import ZarGameInfo

    (tmp_path / "PPSA00005-app0.zar").write_bytes(b"x")
    monkeypatch.setattr(
        game_picker, "zar_game_info", lambda path: ZarGameInfo(None, False, None)
    )
    assert discover_games(str(tmp_path)) == []


def test_discover_games_lists_unreadable_zar_from_name(tmp_path, monkeypatch):
    from app.ui import game_picker

    (tmp_path / "PPSA00005-app0.zar").write_bytes(b"x")
    monkeypatch.setattr(game_picker, "zar_game_info", lambda path: None)
    games = discover_games(str(tmp_path))
    assert [(game.title_id, game.name, game.zar) for game in games] == [
        ("PPSA00005", "PPSA00005", True)
    ]


def test_discover_games_reads_folder_cover(tmp_path):
    folder = tmp_path / "PPSA00000-app0"
    (folder / "sce_sys").mkdir(parents=True)
    (folder / "eboot.bin").write_bytes(b"x")
    (folder / "sce_sys" / "icon0.png").write_bytes(b"icon-bytes")

    games = discover_games(str(tmp_path))
    assert games[0].cover == b"icon-bytes"


def test_game_label_avoids_duplicated_title_id():
    assert game_label(Game("PPSA26344", "Ghost of Y\u014dtei", "/games")) == (
        "Ghost of Y\u014dtei (PPSA26344)"
    )
    assert game_label(Game("PPSA26344", "PPSA26344", "/games")) == "PPSA26344"


def test_game_picker_selection(qt_app, tmp_path):
    game_dir = tmp_path / "PPSA00000-app0"
    game_dir.mkdir()
    (game_dir / "eboot.bin").write_bytes(b"x")
    dialog = GamePickerDialog(str(tmp_path))
    try:
        dialog._play_buttons[0].click()
        assert dialog.result() == QDialog.DialogCode.Accepted
        assert dialog.selected().title_id == "PPSA00000"
    finally:
        dialog.close()


def _make_two_games(tmp_path):
    for title_id in ("PPSA00000", "PPSA00001"):
        game_dir = tmp_path / ("%s-app0" % title_id)
        game_dir.mkdir()
        (game_dir / "eboot.bin").write_bytes(b"x")


def test_game_picker_carousel_focus_changes_game_and_sizes(qt_app, tmp_path):
    _make_two_games(tmp_path)
    dialog = GamePickerDialog(str(tmp_path))
    try:
        dialog.show()
        qt_app.processEvents()
        assert len(dialog._cover_buttons) == 2
        assert dialog.current_game().title_id == "PPSA00000"
        first, second = dialog._cover_buttons
        assert first.width() == 200
        assert second.width() == 132
        second.setFocus(Qt.FocusReason.OtherFocusReason)
        qt_app.processEvents()
        assert dialog.current_game().title_id == "PPSA00001"
        assert second.width() == 200
        assert first.width() == 132
        played = []
        monkeypatch_game = dialog._current
        dialog._choose = lambda game: played.append(game)
        dialog._play_current()
        assert played == [monkeypatch_game]
    finally:
        dialog.close()


def test_game_picker_actions_target_the_focused_game(qt_app, tmp_path):
    _make_two_games(tmp_path)
    dialog = GamePickerDialog(str(tmp_path))
    try:
        dialog.show()
        qt_app.processEvents()
        dialog._cover_buttons[1].setFocus(Qt.FocusReason.OtherFocusReason)
        qt_app.processEvents()
        chosen = []
        dialog._choose = lambda game: chosen.append(game)
        dialog._play_current()
        assert chosen[0].title_id == "PPSA00001"
    finally:
        dialog.close()


def test_game_picker_cross_on_a_cover_starts_the_focused_game(qt_app, tmp_path):
    _make_two_games(tmp_path)
    dialog = GamePickerDialog(str(tmp_path))
    try:
        dialog.show()
        qt_app.processEvents()
        dialog._cover_buttons[1].setFocus(Qt.FocusReason.OtherFocusReason)
        qt_app.processEvents()
        chosen = []
        dialog._choose = lambda game: chosen.append(game)
        dialog._cover_buttons[1].click()
        assert chosen and chosen[0].title_id == "PPSA00001"
    finally:
        dialog.close()


def test_game_picker_mouse_click_only_selects(qt_app, tmp_path):
    from PyQt6.QtTest import QTest

    _make_two_games(tmp_path)
    dialog = GamePickerDialog(str(tmp_path))
    try:
        dialog.show()
        qt_app.processEvents()
        chosen = []
        dialog._choose = lambda game: chosen.append(game)
        QTest.mouseClick(dialog._cover_buttons[1], Qt.MouseButton.LeftButton)
        qt_app.processEvents()
        assert chosen == []
        assert dialog.current_game().title_id == "PPSA00001"
    finally:
        dialog.close()


def test_game_picker_square_opens_the_settings(qt_app, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    _make_game(tmp_path)
    opened = []
    monkeypatch.setattr(
        GameSettingsDialog, "exec", lambda self: (opened.append(self.title_id) or 0)
    )
    dialog = GamePickerDialog(str(tmp_path))
    try:
        dialog.handle_options()
        assert opened == ["PPSA00000"]
    finally:
        dialog.close()


def test_game_picker_focus_groups(qt_app, tmp_path):
    _make_two_games(tmp_path)
    dialog = GamePickerDialog(str(tmp_path))
    try:
        groups = dialog.focus_groups()
        assert groups[0] == list(dialog._cover_buttons)
        assert groups[1] == [dialog._settings_buttons[0], dialog._play_buttons[0]]
        assert groups[2] == [dialog.cancel_button]
    finally:
        dialog.close()


def test_game_picker_empty_state(qt_app, tmp_path):
    dialog = GamePickerDialog(str(tmp_path))
    try:
        assert dialog.focus_groups() == [[dialog.cancel_button]]
    finally:
        dialog.close()


def test_session_card_opens_picker(qt_app, tmp_path, monkeypatch):
    page = LaunchPage(Settings(path=str(tmp_path / "settings.json")))
    started = []
    monkeypatch.setattr(
        page._helper,
        "run",
        lambda args, stdin_data=None: (started.append(list(args)) or True),
    )
    fake_game = Game("PPSA26344", "Ghost of Yotei", "/games/PPSA26344-app0")
    monkeypatch.setattr(
        GamePickerDialog, "exec", lambda self: QDialog.DialogCode.Accepted
    )
    monkeypatch.setattr(GamePickerDialog, "selected", lambda self: fake_game)
    try:
        page._on_card_action("kyty", False)
        assert started == [
            ["session", "start", "PPSA26344", "/games/PPSA26344-app0"]
        ]
    finally:
        page.close()


def test_settings_games_dir_roundtrip(tmp_path):
    path = str(tmp_path / "settings.json")
    custom = str(tmp_path / "PS5")
    Settings(path=path).set("games_dir", custom)
    assert Settings(path=path).get("games_dir") == custom


def _make_game(tmp_path, title_id="PPSA00000"):
    game_dir = tmp_path / ("%s-app0" % title_id)
    game_dir.mkdir()
    (game_dir / "eboot.bin").write_bytes(b"x")
    return game_dir


def test_game_picker_settings_button_opens_dialog(qt_app, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    _make_game(tmp_path)
    opened = []
    monkeypatch.setattr(
        GameSettingsDialog, "exec", lambda self: (opened.append(self.title_id) or 0)
    )
    dialog = GamePickerDialog(str(tmp_path))
    try:
        dialog._settings_buttons[0].click()
        assert opened == ["PPSA00000"]
    finally:
        dialog.close()


def test_game_settings_dialog_saves_profile(qt_app, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    dialog = GameSettingsDialog("PPSA00000", "Test Game")
    try:
        combo = dialog._combos["upscaler"]
        combo.setCurrentIndex(combo.findData("hlx_fsr4"))
        vblank = dialog._combos["vblank"]
        vblank.setCurrentIndex(vblank.findData("120"))
        assert dialog._save() is True
        assert dialog.saved() is True
        saved = kyty_games.load("PPSA00000")
        assert saved is not None
        assert saved.upscaler == "hlx_fsr4"
        assert saved.vblank == "120"
    finally:
        dialog.close()


def test_game_settings_dialog_rejects_managed_key_in_extra_env(
    qt_app, tmp_path, monkeypatch
):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    dialog = GameSettingsDialog("PPSA00000", "Test Game")
    try:
        dialog.env_edit.setPlainText("KYTY_UPSCALER=game")
        assert dialog._save() is False
        assert "KYTY_UPSCALER" in dialog.error_label.text()
        assert kyty_games.load("PPSA00000") is None
    finally:
        dialog.close()


def test_game_settings_dialog_fits_its_content(qt_app, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    dialog = GameSettingsDialog("PPSA00000", "Test Game")
    try:
        scroll = dialog.findChild(QScrollArea)
        assert dialog.height() >= scroll.widget().sizeHint().height()
    finally:
        dialog.close()


def test_game_settings_dialog_fits_its_width(qt_app, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = tmp_path / "KytyPS5-Native" / "patches" / "PPSA00000.json"
    path.parent.mkdir(parents=True)
    mods = [
        {
            "name": "A very long cheat name that would widen the dialog %d" % index,
            "enabled": False,
            "memory": [],
        }
        for index in range(11)
    ]
    path.write_text(
        json.dumps(
            {
                "id": "PPSA00000",
                "name": "A Long Game Name",
                "version": "01.000.000",
                "mods": mods,
            }
        ),
        encoding="utf-8",
    )
    dialog = GameSettingsDialog("PPSA00000", "Test Game")
    try:
        dialog.cheat_combo.addItem("x" * 300)
        dialog.cheat_combo.setVisible(True)
        scroll = dialog.findChild(QScrollArea)
        assert scroll.widget().sizeHint().width() <= dialog.width()
    finally:
        dialog.close()


def test_game_settings_focus_order_follows_the_layout(qt_app, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    dialog = GameSettingsDialog("PPSA00000", "Test Game")
    try:
        flat = [widget for group in dialog.focus_groups() for widget in group]
        assert flat.index(dialog.cheat_download) < flat.index(dialog.cheat_open)
        assert flat.index(dialog.cheat_open) < flat.index(dialog.cheat_combo)
        assert flat.index(dialog.cheat_combo) < flat.index(dialog.env_edit)
    finally:
        dialog.close()


def test_controller_activate_opens_combo_popup(qt_app, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    window = MainWindow(Controller(), Settings(path=str(tmp_path / "settings.json")))
    window.show()
    qt_app.processEvents()
    dialog = GameSettingsDialog("PPSA00000", "Test Game")
    dialog.show()
    qt_app.processEvents()
    try:
        combo = dialog._combos["upscaler"]
        combo.setFocus(Qt.FocusReason.OtherFocusReason)
        qt_app.processEvents()
        window.handle_activate()
        qt_app.processEvents()
        assert QApplication.activePopupWidget() is not None
        window.handle_navigate("down")
        qt_app.processEvents()
        window.handle_activate()
        qt_app.processEvents()
        assert QApplication.activePopupWidget() is None
        assert combo.currentIndex() == 1
    finally:
        dialog.close()
        window.close()


def test_session_card_materializes_before_start(qt_app, tmp_path, monkeypatch):
    page = LaunchPage(Settings(path=str(tmp_path / "settings.json")))
    materialized = []
    monkeypatch.setattr(
        kyty_games,
        "materialize",
        lambda title_id: (materialized.append(title_id) or None),
    )
    monkeypatch.setattr(
        page._helper,
        "run",
        lambda args, stdin_data=None: True,
    )
    fake_game = Game("PPSA26344", "Ghost of Yotei", "/games/PPSA26344-app0")
    monkeypatch.setattr(
        GamePickerDialog, "exec", lambda self: QDialog.DialogCode.Accepted
    )
    monkeypatch.setattr(GamePickerDialog, "selected", lambda self: fake_game)
    try:
        page._on_card_action("kyty", False)
        assert materialized == ["PPSA26344"]
    finally:
        page.close()
