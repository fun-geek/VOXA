"""VOXA Global Shortcut Manager.

Handles registration and processing of the global keyboard shortcut
(Ctrl+Shift+V) for starting and stopping microphone recording.

Uses the Windows ``RegisterHotKey`` API through ctypes, and receives
``WM_HOTKEY`` through a Qt native event filter.  This works regardless of
which window currently has keyboard focus.

Responsibilities:
- Register the global Ctrl+Shift+V hotkey.
- Deliver hotkey presses as the ``shortcut_pressed`` signal.
- Prevent duplicate keyboard events (debounce).
- Clean up the hotkey during application shutdown.
- Report shortcut conflicts instead of failing silently.
"""

from __future__ import annotations

import ctypes
import logging
import time
from ctypes import wintypes
from enum import Enum
from typing import ClassVar, Optional

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal

# ---------------------------------------------------------------------------
# Windows API constants
# ---------------------------------------------------------------------------

WM_HOTKEY = 0x0312

MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004

VK_V = 0x56

# RegisterHotKey IDs must be in the range 0x0000-0xBFFF for applications.
MAX_HOTKEY_ID = 0xBFFF

# Ignore duplicate WM_HOTKEY messages that arrive within this window (seconds).
DEBOUNCE_SECONDS = 0.25

# Set up Windows API handles (absent on non-Windows platforms).
try:
    user32 = ctypes.windll.user32
except (AttributeError, OSError):  # pragma: no cover - non-Windows
    user32 = None

try:
    kernel32 = ctypes.windll.kernel32
except (AttributeError, OSError):  # pragma: no cover - non-Windows
    kernel32 = None


class _WinMSG(ctypes.Structure):
    """Minimal Win32 ``MSG`` structure needed to read WM_HOTKEY fields."""

    _fields_ = [
        ("hWnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


class HotkeyResult(Enum):
    """Results from hotkey processing."""

    HANDLED = "handled"
    IGNORED = "ignored"
    ERROR = "error"


def _message_pointer(message) -> Optional[int]:
    """Convert a Qt native message argument into an integer pointer.

    PySide6 passes the pointer as ``int``; other bindings may pass an
    object supporting ``int()``.  Returns None when it cannot be converted.
    """
    try:
        return int(message)
    except (TypeError, ValueError):
        return None


def _read_message(pointer: int) -> Optional[_WinMSG]:
    """Cast an integer pointer to a Win32 MSG structure."""
    if not pointer:
        return None
    try:
        return ctypes.cast(pointer, ctypes.POINTER(_WinMSG)).contents
    except Exception:  # pragma: no cover - defensive
        return None


class _HotkeyNativeFilter(QAbstractNativeEventFilter):
    """Delivers ``WM_HOTKEY`` thread messages to a :class:`ShortcutManager`."""

    def __init__(self, manager: "ShortcutManager") -> None:
        super().__init__()
        self._manager = manager

    def nativeEventFilter(self, eventType, message):  # noqa: N802 (Qt API name)
        pointer = _message_pointer(message)
        if pointer is None:
            return False, 0

        msg = _read_message(pointer)
        if msg is None or msg.message != WM_HOTKEY:
            return False, 0

        if self._manager.handle_hotkey_message(int(msg.wParam)):
            return True, 0
        return False, 0


class ShortcutManager(QObject):
    """Manages the global Ctrl+Shift+V keyboard shortcut.

    Signals:
        shortcut_pressed: Emitted when Ctrl+Shift+V is pressed.
    """

    shortcut_pressed = Signal()

    # Singleton tracking (also used by tests)
    _instance: "ShortcutManager | None" = None
    _hotkey_registered: bool = False
    _hotkey_id: ClassVar[int] = 1
    _next_id: ClassVar[int] = 1
    _reset_for_testing: bool = False

    def __init__(self) -> None:
        """Create the manager and register the global hotkey."""
        super().__init__()

        self._logger = logging.getLogger(__name__)

        if ShortcutManager._reset_for_testing:
            ShortcutManager._reset_for_testing = False

        if ShortcutManager._instance is not None:
            raise RuntimeError(
                "ShortcutManager is a singleton. "
                "Use the create_shortcut_manager() factory or call "
                "reset_singleton_for_testing() first."
            )

        # Unique ID per instance; a stale registration from a previous run
        # cannot collide with this one.
        self._hotkey_id = ShortcutManager._next_hotkey_id()

        self._is_recording = False
        self._last_key_time = 0.0
        self._last_emit_time = 0.0

        self._native_filter: Optional[_HotkeyNativeFilter] = None
        self._filter_app = None
        self._registered = False

        self._register_hotkey()

        ShortcutManager._instance = self

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    @classmethod
    def _next_hotkey_id(cls) -> int:
        """Return a unique hotkey ID, wrapping at the valid maximum."""
        hotkey_id = cls._next_id
        cls._next_id = hotkey_id + 1 if hotkey_id < MAX_HOTKEY_ID else 1
        return hotkey_id

    @classmethod
    def reset_singleton_for_testing(cls) -> None:
        """Reset singleton state and release any registered hotkey."""
        instance = cls._instance
        if instance is not None:
            try:
                instance._unregister_hotkey()
            except Exception:
                pass
        cls._instance = None
        cls._hotkey_registered = False
        cls._reset_for_testing = True

    def _register_hotkey(self) -> bool:
        """Register the Ctrl+Shift+V global hotkey.

        Returns:
            True if the hotkey is registered, False otherwise.
        """
        if user32 is None:  # pragma: no cover - non-Windows
            self._logger.warning("Global hotkeys are only supported on Windows")
            return False

        try:
            # Remove any stale registration that shares this ID.
            try:
                user32.UnregisterHotKey(None, self._hotkey_id)
            except Exception:
                pass

            registered = user32.RegisterHotKey(
                None,                       # thread-wide hotkey
                self._hotkey_id,
                MOD_CONTROL | MOD_SHIFT,
                VK_V,
            )

            if not registered:
                error_code = ctypes.get_last_error()
                self._logger.error(
                    "Failed to register Ctrl+Shift+V (error %s). "
                    "Another application may already own this shortcut.",
                    error_code,
                )
                self._registered = False
                ShortcutManager._hotkey_registered = False
                return False

            self._registered = True
            ShortcutManager._hotkey_registered = True
            self._logger.info(
                "Global hotkey Ctrl+Shift+V registered successfully (ID: %d)",
                self._hotkey_id,
            )
            return True

        except Exception as exc:
            self._logger.error("Exception during hotkey registration: %s", exc)
            self._registered = False
            return False

    def _unregister_hotkey(self) -> bool:
        """Unregister the global hotkey."""
        if user32 is None:  # pragma: no cover - non-Windows
            return False
        try:
            result = user32.UnregisterHotKey(None, self._hotkey_id)
            if result:
                self._registered = False
                ShortcutManager._hotkey_registered = False
                self._logger.info(
                    "Global hotkey Ctrl+Shift+V unregistered (ID: %d)",
                    self._hotkey_id,
                )
            return bool(result)
        except Exception as exc:
            self._logger.error("Exception during hotkey unregistration: %s", exc)
            return False

    def is_registered(self) -> bool:
        """Return True if the global hotkey is currently registered."""
        return self._registered

    @property
    def hotkey_id(self) -> int:
        """Return the Windows hotkey identifier used by this manager."""
        return self._hotkey_id

    # ------------------------------------------------------------------
    # Event delivery
    # ------------------------------------------------------------------

    def install(self, app=None) -> bool:
        """Install the native event filter on the Qt application.

        Args:
            app: QApplication instance. Defaults to ``QApplication.instance()``.

        Returns:
            True if the filter is installed.
        """
        if self._native_filter is not None:
            return True

        if app is None:
            from PySide6.QtWidgets import QApplication

            app = QApplication.instance()

        if app is None:
            self._logger.error("Cannot install hotkey filter: no QApplication")
            return False

        self._native_filter = _HotkeyNativeFilter(self)
        app.installNativeEventFilter(self._native_filter)
        self._filter_app = app
        self._logger.info("Hotkey native event filter installed")
        return True

    def uninstall(self) -> None:
        """Remove the native event filter from the Qt application."""
        if self._native_filter is not None and self._filter_app is not None:
            try:
                self._filter_app.removeNativeEventFilter(self._native_filter)
            except Exception:
                pass
        self._native_filter = None
        self._filter_app = None

    def handle_hotkey_message(self, hotkey_id: int) -> bool:
        """Handle a WM_HOTKEY message.

        Args:
            hotkey_id: The ``wParam`` value from the native message.

        Returns:
            True if this manager handled the message.
        """
        if hotkey_id != self._hotkey_id:
            return False

        now = time.monotonic()
        if now - self._last_emit_time < DEBOUNCE_SECONDS:
            return True
        self._last_emit_time = now

        self._logger.debug("Ctrl+Shift+V pressed")
        self.shortcut_pressed.emit()
        return True

    def event_filter(self, obj, event) -> bool:
        """Qt event filter fallback for native events.

        The native event filter installed via :meth:`install` is the primary
        delivery path; this method keeps the object usable as a regular Qt
        event filter as well.
        """
        from PySide6.QtCore import QEvent

        if event.type() != QEvent.Type.NativeEvent:
            return False

        try:
            pointer = _message_pointer(event.nativeEvent())
            msg = _read_message(pointer) if pointer else None
            if msg is not None and msg.message == WM_HOTKEY:
                return self.handle_hotkey_message(int(msg.wParam))
        except Exception:
            pass
        return False

    # ------------------------------------------------------------------
    # Recording state helpers (used by tests / callers)
    # ------------------------------------------------------------------

    def is_recording(self) -> bool:
        """Return True if the shortcut manager considers recording active."""
        return self._is_recording

    def set_recording_state(self, is_recording: bool) -> None:
        """Set the recording state with 500 ms debounce protection."""
        current_time = int(time.monotonic() * 1000)

        if current_time - self._last_key_time < 500:
            self._logger.debug("Debouncing recording state change")
            return

        self._is_recording = is_recording
        self._last_key_time = current_time
        self._logger.info(
            "Recording %s", "START" if is_recording else "STOP"
        )

    def reset_debounce(self) -> None:
        """Reset the debounce timer (testing helper)."""
        self._last_key_time = 0

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------

    def cleanup(self) -> None:
        """Unregister the hotkey and release the event filter."""
        self.uninstall()
        self._unregister_hotkey()
        if ShortcutManager._instance is self:
            ShortcutManager._instance = None
        self._logger.info("ShortcutManager cleanup completed")


def create_shortcut_manager(parent=None) -> ShortcutManager:
    """Create the singleton ShortcutManager.

    Args:
        parent: Optional QObject parent for Qt ownership.

    Returns:
        A new ShortcutManager instance.
    """
    ShortcutManager.reset_singleton_for_testing()
    manager = ShortcutManager()
    if parent is not None:
        manager.setParent(parent)
    return manager
