"""DualSense input handling.

Reads the physical DualSense node through evdev in a worker thread and turns
it into high level actions. The node is never grabbed, so other applications
keep working; the allocator only acts while its own window is focused.
"""

from __future__ import annotations

import glob
import os
import select
import time
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import QObject, QThread, pyqtSignal

try:
    import evdev
    from evdev import ecodes

    EVDEV_AVAILABLE = True
except Exception:  # noqa: BLE001 - evdev is optional at runtime
    evdev = None  # type: ignore[assignment]
    ecodes = None  # type: ignore[assignment]
    EVDEV_AVAILABLE = False

DS_VENDOR = 0x054C

BATTERY_HINTS = ("ps-controller", "dualsense", "sony", "wireless controller")


def battery_percent() -> Optional[int]:
    """Best-effort DualSense battery percentage from power_supply sysfs."""

    for directory in sorted(glob.glob("/sys/class/power_supply/*")):
        try:
            name = ""
            for candidate in ("device/name", "name", "model_name"):
                try:
                    with open(os.path.join(directory, candidate), "r", encoding="utf-8") as handle:
                        name += " " + handle.read().strip()
                except OSError:
                    continue
            scope = (directory + " " + name).lower()
            if not any(hint in scope for hint in BATTERY_HINTS):
                continue
            with open(os.path.join(directory, "capacity"), "r", encoding="utf-8") as handle:
                value = int(handle.read().strip())
        except (OSError, ValueError):
            continue
        if 0 <= value <= 100:
            return value
    return None

BUTTON_CROSS = 0x130
BUTTON_CIRCLE = 0x131
BUTTON_TRIANGLE = 0x133
BUTTON_SQUARE = 0x134
BUTTON_L1 = 0x136
BUTTON_R1 = 0x137

REPEAT_DELAY = 0.400
REPEAT_INTERVAL = 0.120
STICK_IGNORE_AFTER_HAT = 0.300
POLL_INTERVAL = 0.05
RESCAN_INTERVAL = 3.0


class ControllerInput(QThread):
    """Worker thread that translates DualSense events into actions."""

    navigate = pyqtSignal(str)
    activate = pyqtSignal()
    back = pyqtSignal()
    newRequested = pyqtSignal()
    optionsRequested = pyqtSignal()
    pageChanged = pyqtSignal(int)
    connectionChanged = pyqtSignal(bool, str)

    def __init__(self, parent: Optional[QObject] = None, device_path: str = "") -> None:
        super().__init__(parent)
        self._running = False
        self._device: Any = None
        self._device_path = ""
        self._preferred_path = device_path
        self._abs_range: Dict[int, tuple] = {}
        self._held: Dict[int, float] = {}
        self._direction: Optional[str] = None
        self._direction_since = 0.0
        self._next_repeat = 0.0
        self._hat_until = 0.0
        self._stick_dir = [0, 0]
        self._hat_dir = [0, 0]
        self._reported_absent = False

    def stop(self) -> None:
        self._running = False

    def _close_device(self, emit_disconnected: bool = False) -> None:
        device = self._device
        self._device = None
        self._device_path = ""
        self._held.clear()
        self._direction = None
        self._direction_since = 0.0
        self._next_repeat = 0.0
        self._hat_until = 0.0
        self._stick_dir = [0, 0]
        self._hat_dir = [0, 0]
        if device is not None:
            try:
                device.close()
            except OSError:
                pass
        if emit_disconnected:
            self._reported_absent = True
            self.connectionChanged.emit(False, "DualSense disconnected")

    def _find_device(self) -> Optional[str]:
        if not EVDEV_AVAILABLE:
            return None
        self._abs_range = {}
        candidates = sorted(glob.glob("/dev/input/event*"))
        if self._preferred_path in candidates:
            candidates.remove(self._preferred_path)
            candidates.insert(0, self._preferred_path)
        for path in candidates:
            try:
                device = evdev.InputDevice(path)
            except OSError:
                continue
            try:
                if device.info.vendor != DS_VENDOR:
                    continue
                if device.info.bustype == ecodes.BUS_VIRTUAL:
                    continue
                phys = (device.phys or "").strip()
                if "uinput" in phys.lower():
                    continue
                capabilities = device.capabilities(absinfo=False)
                keys = set(capabilities.get(ecodes.EV_KEY, []))
                axes = set(capabilities.get(ecodes.EV_ABS, []))
                if BUTTON_CROSS not in keys:
                    continue
                if ecodes.ABS_X not in axes or ecodes.ABS_HAT0X not in axes:
                    continue
                for axis in (ecodes.ABS_X, ecodes.ABS_Y):
                    if axis not in axes:
                        continue
                    try:
                        info = device.absinfo(axis)
                        self._abs_range[axis] = (int(info.min), int(info.max))
                    except OSError:
                        continue
                return path
            finally:
                try:
                    device.close()
                except OSError:
                    pass
        return None

    def _open(self) -> bool:
        path = self._find_device()
        if not path:
            if self._device_path or not self._reported_absent:
                self._device_path = ""
                self._reported_absent = True
                self.connectionChanged.emit(False, "DualSense not connected")
            return False
        try:
            device = evdev.InputDevice(path)
        except OSError:
            return False
        self._device = device
        self._device_path = path
        self._reported_absent = False
        self.connectionChanged.emit(True, "DualSense connected (%s)" % device.name)
        return True

    def run(self) -> None:  # noqa: C901 - event loop
        self._running = True
        last_scan = 0.0
        try:
            while self._running:
                now = time.monotonic()
                if self._device is None:
                    if now - last_scan >= RESCAN_INTERVAL:
                        last_scan = now
                        self._open()
                    time.sleep(POLL_INTERVAL)
                    continue
                try:
                    ready, _, _ = select.select([self._device.fd], [], [], POLL_INTERVAL)
                except (OSError, ValueError):
                    self._close_device(emit_disconnected=True)
                    continue
                if ready:
                    try:
                        for event in self._device.read():
                            self._handle_event(event)
                    except BlockingIOError:
                        continue
                    except OSError:
                        self._close_device(emit_disconnected=True)
                        continue
                self._maybe_repeat(time.monotonic())
        finally:
            self._close_device(emit_disconnected=False)

    def _handle_event(self, event: Any) -> None:
        if not EVDEV_AVAILABLE:
            return
        now = time.monotonic()
        if event.type == ecodes.EV_ABS:
            if event.code == ecodes.ABS_X:
                self._stick_axis(event.code, event.value, "left", "right", now)
            elif event.code == ecodes.ABS_Y:
                self._stick_axis(event.code, event.value, "up", "down", now)
            elif event.code == ecodes.ABS_HAT0X:
                self._hat_dir[0] = -1 if event.value < 0 else (1 if event.value > 0 else 0)
                if event.value:
                    self._hat_until = now + STICK_IGNORE_AFTER_HAT
                self._update_direction(now)
            elif event.code == ecodes.ABS_HAT0Y:
                self._hat_dir[1] = -1 if event.value < 0 else (1 if event.value > 0 else 0)
                if event.value:
                    self._hat_until = now + STICK_IGNORE_AFTER_HAT
                self._update_direction(now)
        elif event.type == ecodes.EV_KEY:
            code = event.code
            if event.value == 1:
                self._held[code] = now
                self._on_button_press(code)
            elif event.value == 0:
                self._held.pop(code, None)
        elif event.type == ecodes.EV_SYN:
            return

    def _stick_axis(self, code: int, value: int, negative: str, positive: str, now: float) -> None:
        if now < self._hat_until:
            return
        low, high = self._abs_range.get(code, (-32768, 32767))
        center = (low + high) / 2.0
        span = max(high - low, 1)
        delta = value - center
        index = 0 if code == ecodes.ABS_X else 1
        if abs(delta) < span * 0.15:
            self._stick_dir[index] = 0
        else:
            self._stick_dir[index] = -1 if delta < 0 else 1
        self._update_direction(now)

    def _update_direction(self, now: float) -> None:
        if self._hat_dir[1]:
            direction = "up" if self._hat_dir[1] < 0 else "down"
        elif self._hat_dir[0]:
            direction = "left" if self._hat_dir[0] < 0 else "right"
        elif self._stick_dir[1]:
            direction = "up" if self._stick_dir[1] < 0 else "down"
        elif self._stick_dir[0]:
            direction = "left" if self._stick_dir[0] < 0 else "right"
        else:
            direction = None
        if direction == self._direction:
            return
        self._direction = direction
        self._direction_since = now
        self._next_repeat = now + REPEAT_DELAY if direction is not None else 0.0
        if direction is not None:
            self.navigate.emit(direction)

    def _clear_direction(self) -> None:
        self._direction = None
        self._direction_since = 0.0
        self._next_repeat = 0.0
        self._stick_dir = [0, 0]
        self._hat_dir = [0, 0]

    def _maybe_repeat(self, now: float) -> None:
        if self._direction is None:
            return
        if now - self._direction_since < REPEAT_DELAY:
            return
        if now >= self._next_repeat:
            self._next_repeat = now + REPEAT_INTERVAL
            self.navigate.emit(self._direction)

    def _on_button_press(self, code: int) -> None:
        if code == BUTTON_CROSS:
            self.activate.emit()
        elif code == BUTTON_CIRCLE:
            self.back.emit()
        elif code == BUTTON_TRIANGLE:
            self.newRequested.emit()
        elif code == BUTTON_SQUARE:
            self.optionsRequested.emit()
        elif code == BUTTON_L1:
            self.pageChanged.emit(-1)
        elif code == BUTTON_R1:
            self.pageChanged.emit(1)
