"""DualSense input tests using a virtual uinput device."""

import os
import re
import time

import pytest

pytest.importorskip("PyQt6")
evdev = pytest.importorskip("evdev")

from app import input as input_mod  # noqa: E402

try:
    from PyQt6.QtCore import QCoreApplication
except ImportError:  # pragma: no cover - PyQt6 is a hard dependency of the app
    QCoreApplication = None

DS_VENDOR = 0x054C
DS_PRODUCT = 0x0CE6

BUTTONS = {
    input_mod.BUTTON_CROSS: evdev.ecodes.BTN_SOUTH,
    input_mod.BUTTON_CIRCLE: evdev.ecodes.BTN_EAST,
    input_mod.BUTTON_TRIANGLE: evdev.ecodes.BTN_NORTH,
    input_mod.BUTTON_SQUARE: evdev.ecodes.BTN_WEST,
    input_mod.BUTTON_L1: evdev.ecodes.BTN_TL,
    input_mod.BUTTON_R1: evdev.ecodes.BTN_TR,
}

ABSOLUTE = {
    evdev.ecodes.ABS_X: evdev.AbsInfo(0, -32768, 32767, 0, 0, 0),
    evdev.ecodes.ABS_Y: evdev.AbsInfo(0, -32768, 32767, 0, 0, 0),
    evdev.ecodes.ABS_HAT0X: evdev.AbsInfo(0, -1, 1, 0, 0, 0),
    evdev.ecodes.ABS_HAT0Y: evdev.AbsInfo(0, -1, 1, 0, 0, 0),
}


def make_device():
    events = {
        evdev.ecodes.EV_KEY: list(BUTTONS.values()),
        evdev.ecodes.EV_ABS: list(ABSOLUTE),
    }
    return evdev.UInput(
        events=events,
        name="Sony DualSense",
        vendor=DS_VENDOR,
        product=DS_PRODUCT,
        version=1,
        bustype=evdev.ecodes.BUS_BLUETOOTH,
        phys="",
    )


@pytest.fixture(scope="module")
def qt_app():
    if QCoreApplication is None:
        pytest.skip("PyQt6 is not available")
    application = QCoreApplication.instance() or QCoreApplication([])
    yield application


@pytest.fixture(scope="module")
def virtual_dualsense():
    try:
        device = make_device()
    except OSError as exc:
        pytest.skip("uinput is not usable: %s" % exc)
    yield device
    device.close()


def device_path(device) -> str:
    path = getattr(device, "path", None)
    if path:
        return str(path)
    match = re.search(r"device\s+(\S+?),", str(device.device))
    return match.group(1) if match else str(device.device)


def wait_for_device(thread, device, timeout=8.0) -> bool:
    target = device_path(device)
    return wait_for(lambda: thread._device_path == target, timeout=timeout)


def wait_for(condition, timeout=5.0, interval=0.02):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if QCoreApplication is not None:
            QCoreApplication.processEvents()
        if condition():
            return True
        time.sleep(interval)
    return False


def test_input_thread_finds_the_physical_node(virtual_dualsense, qt_app):
    thread = input_mod.ControllerInput(device_path=device_path(virtual_dualsense))
    thread.start()
    try:
        assert wait_for_device(thread, virtual_dualsense), "no device found"
        assert thread._device_path
        assert evdev.ecodes.ABS_X in thread._abs_range
    finally:
        thread.stop()
        thread.wait(2000)


def test_cross_emits_activate(virtual_dualsense, qt_app):
    thread = input_mod.ControllerInput(device_path=device_path(virtual_dualsense))
    seen = []
    thread.activate.connect(lambda: seen.append("activate"))
    thread.start()
    try:
        assert wait_for_device(thread, virtual_dualsense)
        virtual_dualsense.write(evdev.ecodes.EV_KEY, evdev.ecodes.BTN_SOUTH, 1)
        virtual_dualsense.syn()
        assert wait_for(lambda: seen)
    finally:
        thread.stop()
        thread.wait(2000)


def test_circle_emits_back(virtual_dualsense, qt_app):
    thread = input_mod.ControllerInput(device_path=device_path(virtual_dualsense))
    seen = []
    thread.back.connect(lambda: seen.append("back"))
    thread.start()
    try:
        assert wait_for_device(thread, virtual_dualsense)
        virtual_dualsense.write(evdev.ecodes.EV_KEY, evdev.ecodes.BTN_EAST, 1)
        virtual_dualsense.syn()
        assert wait_for(lambda: seen)
    finally:
        thread.stop()
        thread.wait(2000)


def test_triangle_emits_new_request(virtual_dualsense, qt_app):
    thread = input_mod.ControllerInput(device_path=device_path(virtual_dualsense))
    seen = []
    thread.newRequested.connect(lambda: seen.append("new"))
    thread.start()
    try:
        assert wait_for_device(thread, virtual_dualsense)
        virtual_dualsense.write(evdev.ecodes.EV_KEY, evdev.ecodes.BTN_NORTH, 1)
        virtual_dualsense.syn()
        assert wait_for(lambda: seen)
    finally:
        thread.stop()
        thread.wait(2000)


def test_square_emits_options_request(virtual_dualsense, qt_app):
    thread = input_mod.ControllerInput(device_path=device_path(virtual_dualsense))
    seen = []
    thread.optionsRequested.connect(lambda: seen.append("options"))
    thread.start()
    try:
        assert wait_for_device(thread, virtual_dualsense)
        virtual_dualsense.write(evdev.ecodes.EV_KEY, evdev.ecodes.BTN_WEST, 1)
        virtual_dualsense.syn()
        assert wait_for(lambda: seen)
    finally:
        thread.stop()
        thread.wait(2000)


def test_shoulder_buttons_change_page(virtual_dualsense, qt_app):
    thread = input_mod.ControllerInput(device_path=device_path(virtual_dualsense))
    pages = []
    thread.pageChanged.connect(pages.append)
    thread.start()
    try:
        assert wait_for_device(thread, virtual_dualsense)
        virtual_dualsense.write(evdev.ecodes.EV_KEY, evdev.ecodes.BTN_TR, 1)
        virtual_dualsense.syn()
        virtual_dualsense.write(evdev.ecodes.EV_KEY, evdev.ecodes.BTN_TL, 1)
        virtual_dualsense.syn()
        assert wait_for(lambda: len(pages) >= 2)
        assert 1 in pages and -1 in pages
    finally:
        thread.stop()
        thread.wait(2000)


def test_dpad_emits_navigation(virtual_dualsense, qt_app):
    thread = input_mod.ControllerInput(device_path=device_path(virtual_dualsense))
    seen = []
    thread.navigate.connect(seen.append)
    thread.start()
    try:
        assert wait_for_device(thread, virtual_dualsense)
        virtual_dualsense.write(evdev.ecodes.EV_ABS, evdev.ecodes.ABS_HAT0X, 1)
        virtual_dualsense.syn()
        virtual_dualsense.write(evdev.ecodes.EV_ABS, evdev.ecodes.ABS_HAT0Y, 1)
        virtual_dualsense.syn()
        assert wait_for(lambda: "right" in seen)
        assert wait_for(lambda: "down" in seen)
        virtual_dualsense.write(evdev.ecodes.EV_ABS, evdev.ecodes.ABS_HAT0X, -1)
        virtual_dualsense.syn()
        virtual_dualsense.write(evdev.ecodes.EV_ABS, evdev.ecodes.ABS_HAT0Y, -1)
        virtual_dualsense.syn()
    finally:
        thread.stop()
        thread.wait(2000)


def test_stick_is_ignored_while_dpad_is_used(virtual_dualsense, qt_app):
    virtual_dualsense.write(evdev.ecodes.EV_ABS, evdev.ecodes.ABS_HAT0X, -1)
    virtual_dualsense.write(evdev.ecodes.EV_ABS, evdev.ecodes.ABS_HAT0Y, -1)
    virtual_dualsense.syn()
    time.sleep(0.2)
    thread = input_mod.ControllerInput(device_path=device_path(virtual_dualsense))
    seen = []
    thread.navigate.connect(seen.append)
    thread.start()
    try:
        assert wait_for_device(thread, virtual_dualsense)
        virtual_dualsense.write(evdev.ecodes.EV_ABS, evdev.ecodes.ABS_HAT0X, 1)
        virtual_dualsense.syn()
        assert wait_for(lambda: "right" in seen)
        seen.clear()
        virtual_dualsense.write(evdev.ecodes.EV_ABS, evdev.ecodes.ABS_X, 32000)
        virtual_dualsense.syn()
        time.sleep(0.4)
        assert seen == [], "stick was used while the d-pad was active"
    finally:
        thread.stop()
        thread.wait(2000)


def test_non_dualsense_devices_are_ignored(virtual_dualsense, qt_app):
    thread = input_mod.ControllerInput(device_path=device_path(virtual_dualsense))
    thread.start()
    try:
        assert wait_for_device(thread, virtual_dualsense)
        assert "DualSense" in thread._device.name
    finally:
        thread.stop()
        thread.wait(2000)


def test_virtual_devices_are_not_used(qt_app):
    events = {
        evdev.ecodes.EV_KEY: list(BUTTONS.values()),
        evdev.ecodes.EV_ABS: list(ABSOLUTE),
    }
    try:
        clone = evdev.UInput(
            events=events,
            name="Sony DualSense",
            vendor=DS_VENDOR,
            product=DS_PRODUCT,
            version=1,
            bustype=evdev.ecodes.BUS_VIRTUAL,
            phys="",
        )
    except OSError as exc:
        pytest.skip("uinput is not usable: %s" % exc)
    try:
        path = device_path(clone)
        thread = input_mod.ControllerInput(device_path=path)
        assert thread._find_device() != path
    finally:
        clone.close()


def test_bluetooth_device_without_phys_is_found(virtual_dualsense, qt_app):
    path = device_path(virtual_dualsense)
    thread = input_mod.ControllerInput(device_path=path)
    assert thread._find_device() == path


class FakeAxisEvent:
    def __init__(self, code, value):
        self.type = evdev.ecodes.EV_ABS
        self.code = code
        self.value = value


def test_dpad_polarity_matches_the_linux_hat_axis(qt_app):
    thread = input_mod.ControllerInput()
    seen = []
    thread.navigate.connect(seen.append)
    thread._handle_event(FakeAxisEvent(evdev.ecodes.ABS_HAT0X, -1))
    assert seen == ["left"]
    thread._handle_event(FakeAxisEvent(evdev.ecodes.ABS_HAT0X, 0))
    thread._handle_event(FakeAxisEvent(evdev.ecodes.ABS_HAT0Y, -1))
    assert seen == ["left", "up"]
    thread._handle_event(FakeAxisEvent(evdev.ecodes.ABS_HAT0Y, 1))
    assert seen == ["left", "up", "down"]
    thread._handle_event(FakeAxisEvent(evdev.ecodes.ABS_HAT0Y, 0))
    assert seen == ["left", "up", "down"]


def test_bluetooth_stick_range_is_centred_not_zero(qt_app):
    thread = input_mod.ControllerInput()
    thread._abs_range = {evdev.ecodes.ABS_X: (0, 255)}
    seen = []
    thread.navigate.connect(seen.append)
    thread._stick_axis(evdev.ecodes.ABS_X, 129, "left", "right", time.monotonic())
    assert seen == [], "a centred Bluetooth stick must not navigate"
    thread._stick_axis(evdev.ecodes.ABS_X, 255, "left", "right", time.monotonic())
    assert seen == ["right"]
    thread._stick_axis(evdev.ecodes.ABS_X, 0, "left", "right", time.monotonic())
    assert seen == ["right", "left"]
    thread._clear_direction()
    thread._abs_range = {evdev.ecodes.ABS_X: (-32768, 32767)}
    thread._stick_axis(evdev.ecodes.ABS_X, 0, "left", "right", time.monotonic())
    assert seen == ["right", "left"], "a centred USB stick must not navigate"


def test_stick_jitter_keeps_the_perpendicular_direction(qt_app):
    thread = input_mod.ControllerInput()
    thread._abs_range = {
        evdev.ecodes.ABS_X: (0, 255),
        evdev.ecodes.ABS_Y: (0, 255),
    }
    seen = []
    thread.navigate.connect(seen.append)
    now = time.monotonic()
    thread._stick_axis(evdev.ecodes.ABS_X, 0, "left", "right", now)
    assert seen == ["left"]
    repeat = thread._next_repeat
    thread._stick_axis(evdev.ecodes.ABS_Y, 129, "up", "down", now + 0.01)
    assert thread._direction == "left"
    assert thread._next_repeat == repeat
    assert seen == ["left"]


def test_held_stick_jitter_does_not_reset_the_repeat_timer(qt_app):
    thread = input_mod.ControllerInput()
    thread._abs_range = {evdev.ecodes.ABS_X: (0, 255)}
    seen = []
    thread.navigate.connect(seen.append)
    now = time.monotonic()
    thread._stick_axis(evdev.ecodes.ABS_X, 255, "left", "right", now)
    repeat = thread._next_repeat
    thread._stick_axis(evdev.ecodes.ABS_X, 255, "left", "right", now + 0.05)
    assert thread._next_repeat == repeat
    assert seen == ["right"]


def test_dpad_keeps_priority_over_a_centred_stick(qt_app):
    thread = input_mod.ControllerInput()
    thread._abs_range = {evdev.ecodes.ABS_X: (0, 255)}
    seen = []
    thread.navigate.connect(seen.append)
    thread._handle_event(FakeAxisEvent(evdev.ecodes.ABS_HAT0Y, -1))
    assert seen == ["up"]
    thread._hat_until = 0.0
    thread._handle_event(FakeAxisEvent(evdev.ecodes.ABS_X, 128))
    assert thread._direction == "up"
    assert seen == ["up"]
