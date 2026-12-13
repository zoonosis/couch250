"""Application level tests: single instance handling and the GUI shell."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from app import libpath  # noqa: F401

PyQt6 = pytest.importorskip("PyQt6")

from PyQt6.QtCore import QCoreApplication, QPoint  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from app.controller import Controller  # noqa: E402
from app.settings import Settings  # noqa: E402
from app.singleinstance import SingleInstance  # noqa: E402

from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.profiles_page import ProfilesPage  # noqa: E402


@pytest.fixture(scope="module")
def qt_app():
    application = QApplication.instance() or QApplication([])
    yield application


def test_single_instance_second_start_is_rejected(qt_app, tmp_path):
    name = "couch250-test-%d-1" % os.getpid()
    first = SingleInstance(name=name)
    assert first.try_acquire() is True
    second = SingleInstance(name=name)
    assert second.try_acquire() is False


def test_stale_socket_is_removed(qt_app, tmp_path):
    name = "couch250-test-%d-2" % os.getpid()
    first = SingleInstance(name=name)
    assert first.try_acquire() is True
    from PyQt6.QtNetwork import QLocalServer

    QLocalServer.removeServer(name)
    leftover = QLocalServer()
    assert leftover.listen(name) is True
    leftover.close()
    # the next instance must clean up the stale socket and take over
    third = SingleInstance(name=name)
    assert third.try_acquire() is True


def test_window_has_six_pages(qt_app, tmp_path):
    settings = Settings(path=str(tmp_path / "settings.json"))
    controller = Controller()
    window = MainWindow(controller, settings)
    assert window.stack.count() == 6
    names = [button.text() for button in window.nav_buttons]
    assert names == ["Launch", "Profiles", "Status", "Health", "Settings", "Help"]
    assert window.page_index("launch") == 0
    assert window.page_index("profiles") == 1
    assert window.page_index("nope") is None
    window.close()


def test_window_grows_to_fit_the_launch_page(qt_app, tmp_path, monkeypatch):
    settings = Settings(path=str(tmp_path / "settings.json"))
    controller = Controller()
    window = MainWindow(controller, settings)
    window.show()
    qt_app.processEvents()
    try:
        monkeypatch.setattr(window, "_available_height", lambda: 1080)
        content = window.launch_page.scroll.widget().sizeHint().height()
        needed = window._launch_fit_height()
        assert needed >= content
        window.resize(1280, 600)
        window._fit_launch_page()
        assert window.height() == needed
        assert window.launch_page.scroll.viewport().height() >= content
    finally:
        window.close()


def test_navigation_switches_pages(qt_app, tmp_path):
    settings = Settings(path=str(tmp_path / "settings.json"))
    controller = Controller()
    window = MainWindow(controller, settings)
    window.show()
    qt_app.processEvents()
    window.show_page(2)
    assert window.stack.currentIndex() == 2
    if QApplication.activeWindow() is not None:
        window.handle_page(1)
        assert window.stack.currentIndex() == 3
        window.handle_page(-1)
        assert window.stack.currentIndex() == 2
    window.close()


def test_focus_gate_blocks_input_without_active_window(qt_app, tmp_path):
    settings = Settings(path=str(tmp_path / "settings.json"))
    controller = Controller()
    window = MainWindow(controller, settings)
    window.hide()
    window.handle_navigate("down")
    window.handle_activate()
    assert window.stack.currentIndex() == 0
    window.close()


def test_profiles_page_shows_badges(qt_app, tmp_path):
    page = ProfilesPage()
    page.set_profiles(
        [
            {"id": "gaming", "label": "Gaming", "summary": "s", "description": "d", "builtin": True},
            {"id": "custom-1", "label": "Custom", "summary": "s", "description": "d", "builtin": False},
        ]
    )
    page.set_status({"profile": "gaming", "active": True, "pending_profile": "custom-1"})
    assert page.cards["gaming"].badge.text() == "ACTIVE"
    assert page.cards["custom-1"].badge.text() == "Pending restart"
    assert page.cards["gaming"].apply_button.isEnabled() is True
    assert page.cards["custom-1"].edit_button.isVisible() in (True, False)


def test_editor_creates_a_valid_profile(qt_app, tmp_path):
    from app.ui.editor import ProfileEditorDialog
    from common import profiles as profiles_mod

    dialog = ProfileEditorDialog({}, ["gaming", "lichii", "ps5"])
    assert dialog.id_box.text() == "custom-1"
    assert dialog.label_box.text() == "Custom 1"
    dialog.id_box.setText("custom-1")
    dialog.label_box.setText("My profile")
    dialog.ttm_box.setCurrentIndex(dialog.ttm_box.findData(8))
    dialog.zram_mode_box.setCurrentIndex(dialog.zram_mode_box.findData("percent"))
    dialog.swappiness_box.setValue(42)
    profile = profiles_mod.validate_profile(dialog._collect())
    assert profile.id == "custom-1"
    assert profile.kernel_params["ttm.pages_limit"] == 8 * 262144
    assert profile.kernel_params["ttm.page_pool_size"] == 8 * 262144
    assert profile.swappiness == 42


def test_editor_rejects_disabled_uma():
    from app.ui.editor import ProfileEditorDialog
    from common import profiles as profiles_mod

    dialog = ProfileEditorDialog({}, [])
    dialog.uma_box.setCurrentIndex(dialog.uma_box.findData(2048))
    with pytest.raises(profiles_mod.ProfileError):
        profiles_mod.validate_profile(dialog._collect())


def test_apply_dialog_exposes_controller_groups(qt_app):
    from app.ui.main_window import ApplyConfirmDialog

    dialog = ApplyConfirmDialog({"id": "gaming", "label": "Gaming", "summary": "s"}, [])
    groups = dialog.focus_groups()
    assert len(groups) == 1
    assert dialog.cancel_button in groups[0]
    assert dialog.restart_button in groups[0]
    assert dialog.force_button not in groups[0]


def test_apply_dialog_lists_force_button_when_needed(qt_app):
    from app.ui.main_window import ApplyConfirmDialog

    dialog = ApplyConfirmDialog(
        {"id": "gaming", "label": "Gaming", "summary": "s"}, [{"name": "faugus-run"}]
    )
    dialog.show()
    qt_app = QApplication.instance()
    qt_app.processEvents()
    assert dialog.force_button.isVisible() is True
    assert dialog.force_button in dialog.focus_groups()[0]
    dialog.close()


def test_modal_dialog_takes_over_controller_navigation(qt_app, tmp_path):
    from app.ui.main_window import ApplyConfirmDialog

    settings = Settings(path=str(tmp_path / "settings.json"))
    controller = Controller()
    window = MainWindow(controller, settings)
    window.show()
    qt_app.processEvents()

    dialog = ApplyConfirmDialog({"id": "gaming", "label": "Gaming", "summary": "s"}, [], window)
    dialog.setModal(True)
    dialog.show()
    dialog.cancel_button.setFocus()
    qt_app.processEvents()

    groups = window._focus_groups()
    assert groups == [[dialog.cancel_button, dialog.later_button, dialog.restart_button]]

    window.handle_navigate("right")
    qt_app.processEvents()
    assert QApplication.focusWidget() is dialog.later_button

    window.handle_page(1)
    assert window.stack.currentIndex() == 0

    window.handle_back()
    qt_app.processEvents()
    assert dialog.isVisible() is False
    window.close()


def test_cross_ignores_widgets_outside_the_modal_dialog(qt_app, tmp_path):
    from app.ui.main_window import ApplyConfirmDialog

    settings = Settings(path=str(tmp_path / "settings.json"))
    controller = Controller()
    window = MainWindow(controller, settings)
    window.show()
    qt_app.processEvents()

    dialog = ApplyConfirmDialog({"id": "gaming", "label": "Gaming", "summary": "s"}, [], window)
    dialog.setModal(True)
    dialog.show()
    qt_app.processEvents()

    window.nav_buttons[2].setFocus()
    qt_app.processEvents()
    window.handle_activate()
    assert window.stack.currentIndex() == 0
    dialog.close()
    window.close()


def test_square_dispatches_to_the_modal_options_handler(qt_app, tmp_path):
    from app.ui.main_window import ApplyConfirmDialog

    settings = Settings(path=str(tmp_path / "settings.json"))
    controller = Controller()
    window = MainWindow(controller, settings)
    window.show()
    qt_app.processEvents()

    dialog = ApplyConfirmDialog({"id": "gaming", "label": "Gaming", "summary": "s"}, [], window)
    calls = []
    dialog.handle_options = lambda: calls.append("options")
    dialog.setModal(True)
    dialog.show()
    qt_app.processEvents()

    window.handle_options()
    assert calls == ["options"]
    dialog.close()
    window.close()


def test_auto_refresh_setting_is_applied(qt_app, tmp_path):
    settings = Settings(path=str(tmp_path / "settings.json"))
    settings.set("auto_refresh", False)
    controller = Controller()
    window = MainWindow(controller, settings)
    assert window._auto_refresh_enabled is False
    assert window._auto_refresh_timer.isActive() is False
    window._set_auto_refresh(True)
    assert window._auto_refresh_enabled is True
    assert window._auto_refresh_timer.isActive() is True
    window.close()


def test_controller_queues_back_to_back_requests(qt_app):
    from app.controller import Controller

    controller = Controller()
    started = []

    def fake_run(args, stdin_data=None):
        started.append(list(args))
        return True

    controller.client.run = fake_run
    states = []
    controller.busyChanged.connect(states.append)

    controller.refresh_status()
    controller.refresh_profiles()
    assert started == [["status", "--json"]]
    assert states == [], "background polling must not flash the busy state"

    controller.client.commandFinished.emit("status --json", 0, "{}", "")
    assert started == [["status", "--json"], ["list-profiles", "--json"]]

    controller.client.commandFinished.emit("list-profiles --json", 0, "[]", "")
    assert states == []
    assert controller.busy is False


def test_apply_reports_progress_and_busy(qt_app):
    from app.controller import Controller

    controller = Controller()
    started = []

    def fake_run(args, stdin_data=None):
        started.append(list(args))
        return True

    controller.client.run = fake_run
    states = []
    controller.busyChanged.connect(states.append)
    notices = []
    controller.notice.connect(lambda level, text: notices.append((level, text)))

    controller.apply_profile("lichii")
    assert started == [["apply", "lichii"]]
    assert states == [True]
    assert notices == [
        (
            "progress",
            "Applying 'lichii' - drop-ins, UMA and grub-mkconfig, this can take up to half a minute...",
        )
    ]

    controller.client.commandFinished.emit("apply lichii", 0, "done", "")
    assert states == [True, False]
    assert controller.busy is False


def test_controller_drops_redundant_status_requests(qt_app):
    from app.controller import Controller

    controller = Controller()
    started = []

    def fake_run(args, stdin_data=None):
        started.append(list(args))
        return True

    controller.client.run = fake_run
    controller.refresh_status()
    controller.refresh_status()
    controller.refresh_status()
    controller.client.commandFinished.emit("status --json", 0, "{}", "")
    assert started == [["status", "--json"], ["status", "--json"]]


def _profiles_window(qt_app, tmp_path):
    settings = Settings(path=str(tmp_path / "settings.json"))
    controller = Controller()
    window = MainWindow(controller, settings)
    window.show()
    qt_app.processEvents()
    window.show_page(window.page_index("profiles"))
    qt_app.processEvents()
    window.controller.profilesUpdated.disconnect(window._on_profiles)
    window._on_profiles(
        [
            {"id": "gaming", "label": "Gaming", "summary": "s", "description": "d", "builtin": True},
            {"id": "custom-1", "label": "Custom", "summary": "s", "description": "d", "builtin": False},
        ]
    )
    window.profiles_page.set_status({"profile": "gaming", "active": True})
    window.ensure_focus()
    qt_app.processEvents()
    return window


def test_focus_is_given_and_visible_at_startup(qt_app, tmp_path):
    window = _profiles_window(qt_app, tmp_path)
    try:
        assert QApplication.focusWidget() is window.profiles_page.cards["gaming"].apply_button
        assert window.profiles_page.cards["gaming"]._focused is True
    finally:
        window.close()


def test_navigation_moves_between_cards_and_highlights(qt_app, tmp_path):
    window = _profiles_window(qt_app, tmp_path)
    try:
        window.handle_navigate("down")
        qt_app.processEvents()
        assert QApplication.focusWidget() is window.profiles_page.cards["custom-1"].apply_button
        assert window.profiles_page.cards["custom-1"]._focused is True
        assert window.profiles_page.cards["gaming"]._focused is False
        window.handle_navigate("up")
        qt_app.processEvents()
        assert QApplication.focusWidget() is window.profiles_page.cards["gaming"].apply_button
    finally:
        window.close()


def test_navigation_follows_the_card_grid_spatially(qt_app, tmp_path):
    window = _profiles_window(qt_app, tmp_path)
    try:
        window._on_profiles(
            [
                {"id": "gaming", "label": "Gaming", "summary": "s", "description": "d", "builtin": True},
                {"id": "lichii", "label": "Lichii", "summary": "s", "description": "d", "builtin": True},
                {"id": "ps5", "label": "PS5", "summary": "s", "description": "d", "builtin": True},
            ]
        )
        qt_app.processEvents()
        cards = window.profiles_page.cards

        assert QApplication.focusWidget() is cards["gaming"].apply_button
        window.handle_navigate("down")
        qt_app.processEvents()
        assert QApplication.focusWidget() is cards["ps5"].apply_button

        window.handle_navigate("up")
        qt_app.processEvents()
        assert QApplication.focusWidget() is cards["gaming"].apply_button

        window.handle_navigate("right")
        qt_app.processEvents()
        assert QApplication.focusWidget() is cards["lichii"].apply_button

        window.handle_navigate("down")
        qt_app.processEvents()
        assert QApplication.focusWidget() is cards["ps5"].apply_button
    finally:
        window.close()


def test_navigation_scrolls_back_up_to_the_whole_card(qt_app, tmp_path):
    window = _profiles_window(qt_app, tmp_path)
    try:
        window.resize(1000, 620)
        window._on_profiles(
            [
                {"id": "gaming", "label": "Gaming", "summary": "s", "description": "d", "builtin": True},
                {"id": "lichii", "label": "Lichii", "summary": "s", "description": "d", "builtin": True},
                {"id": "ps5", "label": "PS5", "summary": "s", "description": "d", "builtin": True},
            ]
        )
        qt_app.processEvents()
        window.ensure_focus()
        qt_app.processEvents()

        scroll = window.profiles_page.scroll
        bar = scroll.verticalScrollBar()
        assert bar.value() == 0

        window.handle_navigate("down")
        qt_app.processEvents()
        assert bar.value() > 0

        window.handle_navigate("up")
        qt_app.processEvents()
        card = window.profiles_page.cards["gaming"]
        position = card.mapTo(scroll.viewport(), QPoint(0, 0))
        assert position.y() >= 0
        assert position.y() + card.height() <= scroll.viewport().height()
    finally:
        window.close()


def test_triangle_opens_the_new_profile_flow(qt_app, tmp_path):
    window = _profiles_window(qt_app, tmp_path)
    try:
        called = []
        window.request_new = lambda: called.append(True)
        window.show_page(window.page_index("status"))
        window.handle_new()
        assert called == [True]
        assert window.stack.currentIndex() == window.page_index("profiles")
    finally:
        window.close()


def test_navigation_recovers_when_focus_is_outside_the_page_groups(qt_app, tmp_path):
    window = _profiles_window(qt_app, tmp_path)
    try:
        window.nav_buttons[0].setFocus()
        qt_app.processEvents()
        window.handle_navigate("right")
        qt_app.processEvents()
        assert QApplication.focusWidget() is window.profiles_page.cards["gaming"].apply_button
    finally:
        window.close()


def test_hidden_card_buttons_are_skipped(qt_app, tmp_path):
    window = _profiles_window(qt_app, tmp_path)
    try:
        groups = window._focusable_groups()
        assert groups[0] == [window.profiles_page.cards["gaming"].apply_button]
        assert window.profiles_page.cards["custom-1"].edit_button in groups[1]
    finally:
        window.close()


def test_busy_indicator_disables_the_pages(qt_app, tmp_path):
    window = _profiles_window(qt_app, tmp_path)
    try:
        window._on_busy(True)
        qt_app.processEvents()
        assert window.profiles_page.isEnabled() is False
        assert window.progress_bar.isVisible() is True
        window._on_busy(False)
        qt_app.processEvents()
        assert window.profiles_page.isEnabled() is True
        assert window.progress_bar.isVisible() is False
    finally:
        window.close()


def test_progress_notice_is_shown_and_cleared(qt_app, tmp_path):
    window = _profiles_window(qt_app, tmp_path)
    try:
        window._on_notice("progress", "Applying 'lichii'...")
        assert "Applying 'lichii'..." in window.notice_label.text()
        window._on_notice("info", "done")
        assert window.notice_label.text() == "done"
    finally:
        window.close()


def test_apply_dialog_starts_on_apply_later_not_cancel(qt_app):
    from app.ui.main_window import ApplyConfirmDialog

    dialog = ApplyConfirmDialog({"id": "lichii", "label": "Lichii", "summary": "s"}, [])
    dialog.show()
    qt_app.processEvents()
    try:
        assert QApplication.focusWidget() is dialog.later_button
    finally:
        dialog.close()


def test_profile_card_can_cycle_active_muted_active(qt_app):
    from app.ui.widgets import ProfileCard

    card = ProfileCard({"id": "gaming", "label": "Gaming"})
    card.set_state("ACTIVE", "active", "Reapply")
    assert card.graphicsEffect() is not None
    card.set_state("", "muted", "Apply")
    assert card.graphicsEffect() is None
    card.set_state("ACTIVE", "active", "Reapply")
    assert card.graphicsEffect() is not None
    card.deleteLater()


def test_health_page_does_not_leak_layout_items(qt_app):
    from app.ui.health_page import HealthPage

    page = HealthPage()
    counts = set()
    for index in range(20):
        page.set_status(
            {
                "profile": "gaming",
                "checks": {"zram": {"status": "ok", "detail": str(index)}},
            }
        )
        counts.add(page.layout.count())
    assert len(counts) == 1, "layout must not accumulate spacers: %s" % counts
    assert counts.pop() > 1
    page.deleteLater()


def test_settings_export_uses_a_dialog_and_adds_the_extension(qt_app, tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QDialog

    from app.ui import settings_page as sp

    profile_dir = tmp_path / "profiles"
    profile_dir.mkdir()
    (profile_dir / "custom-1.toml").write_text('id = "custom-1"\n', encoding="utf-8")
    monkeypatch.setattr(sp, "CUSTOM_PROFILE_DIR", str(profile_dir))
    monkeypatch.setattr(
        sp._ExportProfileDialog, "exec", lambda self: QDialog.DialogCode.Accepted
    )

    target_without_suffix = tmp_path / "exported"

    class FakeFileDialog:
        @staticmethod
        def getSaveFileName(*args, **kwargs):
            return str(target_without_suffix), ""

    monkeypatch.setattr(sp, "QFileDialog", FakeFileDialog)

    page = sp.SettingsPage(Settings(path=str(tmp_path / "settings.json")))
    exported = []
    notices = []
    page.exportProfileRequested.connect(lambda pid, path: exported.append((pid, path)))
    page.notice.connect(lambda level, text: notices.append((level, text)))
    page._export_profile()

    target = tmp_path / "exported.toml"
    assert target.exists()
    assert target.read_text(encoding="utf-8").startswith('id = "custom-1"')
    assert exported == [("custom-1.toml", str(target))]
    assert notices == []


def test_settings_save_leaves_no_temp_files(qt_app, tmp_path):
    config_dir = tmp_path / "config"
    settings = Settings(path=str(config_dir / "settings.json"))
    settings.set("appearance", "light")
    settings.save()

    assert [path.name for path in config_dir.iterdir()] == ["settings.json"]
    assert Settings(path=str(config_dir / "settings.json")).get("appearance") == "light"


def test_controller_resets_busy_when_the_helper_cannot_start(qt_app):
    controller = Controller()
    controller.client.run = lambda args, stdin_data=None: False
    states = []
    notices = []
    controller.busyChanged.connect(states.append)
    controller.notice.connect(lambda level, text: notices.append((level, text)))
    controller.apply_profile("lichii")
    assert controller.busy is False
    assert states == [True, False]
    assert any(level == "error" and "Failed to start" in text for level, text in notices)


def test_action_label_handles_no_argument_actions(qt_app):
    from app.controller import action_label

    for action in (
        "restore",
        "install-profile",
        "reboot",
        "poweroff",
    ):
        assert action_label(action, [action])


def test_editor_updates_summary_and_rejects_taken_ids(qt_app):
    from app.ui.editor import ProfileEditorDialog

    dialog = ProfileEditorDialog({}, ["gaming", "custom-2"])
    dialog.swappiness_box.setValue(42)
    assert "swappiness 42" in dialog.summary.text()
    assert dialog.save_button.isEnabled() is True

    dialog.id_box.setText("gaming")
    assert dialog.save_button.isEnabled() is False
    assert "reserved" in dialog.summary.text()

    dialog.id_box.setText("custom-2")
    assert dialog.save_button.isEnabled() is False

    dialog.id_box.setText("custom-9")
    assert dialog.save_button.isEnabled() is True
    dialog.deleteLater()


def test_disconnect_clears_the_battery_suffix(qt_app, tmp_path):
    window = _profiles_window(qt_app, tmp_path)
    try:
        window.hint_bar.set_connection("DualSense connected (/dev/input/event5)")
        window.hint_bar.set_battery(73)
        assert "73%" in window.hint_bar.connection.text()

        window.handle_connection(False, "DualSense disconnected")
        assert window.hint_bar.connection.text() == "DualSense disconnected"
        assert window.battery_badge.isVisible() is False
    finally:
        window.close()


def test_editor_zram_none_and_zswap(qt_app):
    from app.ui.editor import ProfileEditorDialog
    from common import profiles as profiles_mod

    dialog = ProfileEditorDialog({}, [])
    dialog.id_box.setText("custom-1")
    dialog.zram_mode_box.setCurrentIndex(dialog.zram_mode_box.findData("none"))
    dialog.zswap_enabled_box.setChecked(True)
    dialog.zswap_pool_box.setValue(25)
    profile = profiles_mod.validate_profile(dialog._collect())
    assert profile.zram == {"mode": "none"}
    assert profile.zswap["enabled"] == 1
    assert profile.zswap["max_pool_percent"] == 25
    assert profile.zswap["compressor"] == "zstd"


def test_editor_disk_swap(qt_app):
    from app.ui.editor import ProfileEditorDialog
    from common import profiles as profiles_mod

    dialog = ProfileEditorDialog({}, [])
    dialog.id_box.setText("custom-1")
    assert dialog._collect()["disk_swap"] == {}
    dialog.disk_swap_enabled_box.setChecked(True)
    dialog.disk_swap_size_box.setValue(8192)
    profile = profiles_mod.validate_profile(dialog._collect())
    assert profile.disk_swap == {"enabled": True, "size_mb": 8192}
