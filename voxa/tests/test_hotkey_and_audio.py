"""Regression tests for hotkey message delivery and audio helpers.

These cover the two bugs that made the app appear "not working":
- WM_HOTKEY messages were never parsed/installed.
- Audio recorded at a forced 16 kHz mono on a multi-channel device
  produced silence, and was never resampled.
"""

from __future__ import annotations

import ctypes

import numpy as np

from voxa.audio.recorder import _resample_to_target
from voxa.core.shortcut_manager import (
    WM_HOTKEY,
    ShortcutManager,
    _WinMSG,
    _read_message,
    create_shortcut_manager,
)


class TestHotkeyMessageParsing:
    """WM_HOTKEY structures must be decoded correctly."""

    def test_read_message_reads_hotkey_fields(self) -> None:
        msg = _WinMSG()
        msg.message = WM_HOTKEY
        msg.wParam = 7
        pointer = ctypes.cast(ctypes.pointer(msg), ctypes.c_void_p).value

        parsed = _read_message(pointer)

        assert parsed is not None
        assert parsed.message == WM_HOTKEY
        assert int(parsed.wParam) == 7

    def test_read_message_handles_null_pointer(self) -> None:
        assert _read_message(0) is None


class TestHotkeyDispatch:
    """Only the manager's own hotkey ID should trigger the signal."""

    def setup_method(self) -> None:
        ShortcutManager.reset_singleton_for_testing()

    def teardown_method(self) -> None:
        ShortcutManager.reset_singleton_for_testing()

    def test_matching_id_emits_signal(self) -> None:
        manager = create_shortcut_manager()
        calls: list[int] = []
        manager.shortcut_pressed.connect(lambda: calls.append(1))

        assert manager.handle_hotkey_message(manager.hotkey_id) is True
        assert len(calls) == 1

    def test_other_id_is_ignored(self) -> None:
        manager = create_shortcut_manager()
        calls: list[int] = []
        manager.shortcut_pressed.connect(lambda: calls.append(1))

        assert manager.handle_hotkey_message(manager.hotkey_id + 100) is False
        assert calls == []

    def test_duplicate_messages_are_debounced(self) -> None:
        manager = create_shortcut_manager()
        calls: list[int] = []
        manager.shortcut_pressed.connect(lambda: calls.append(1))

        manager.handle_hotkey_message(manager.hotkey_id)
        manager.handle_hotkey_message(manager.hotkey_id)

        assert len(calls) == 1


class TestResampling:
    """Captured audio must be converted to 16 kHz mono correctly."""

    def test_resample_changes_length(self) -> None:
        source = np.zeros(44100, dtype=np.float32)
        result = _resample_to_target(source, 44100, 16000)
        assert abs(result.size - 16000) <= 2
        assert result.dtype == np.float32

    def test_same_rate_is_unchanged(self) -> None:
        source = np.linspace(-0.5, 0.5, 16000, dtype=np.float32)
        result = _resample_to_target(source, 16000, 16000)
        assert result.size == source.size
        np.testing.assert_allclose(result, source)
