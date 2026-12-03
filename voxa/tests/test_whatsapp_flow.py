"""Tests for the WhatsApp approval flow and its state transitions.

These tests exercise the UI objects but never open WhatsApp or a browser.
"""

from __future__ import annotations

import pytest

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from voxa.core.state_manager import StateManager, VoxaState
from voxa.ui.editor_screen import EditorScreen
from voxa.ui.main_screen import MainScreen
from voxa.ui.main_window import VoxaMainWindow
from voxa.ui.whatsapp_dialog import WhatsAppPreviewDialog
from voxa.whatsapp.launcher import LaunchResult


@pytest.fixture(scope="module")
def qt_app():
    """Provide a QApplication for the widget tests."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _to_draft_ready(manager: StateManager) -> None:
    assert manager.transition_to(VoxaState.RECORDING)
    assert manager.transition_to(VoxaState.PROCESSING)
    assert manager.transition_to(VoxaState.DRAFT_READY)


class TestApprovalTransitions:
    """The hand-off path and its cancel/retry escape hatches."""

    def test_full_hand_off_path(self) -> None:
        manager = StateManager()
        _to_draft_ready(manager)

        assert manager.transition_to(VoxaState.RECIPIENT_SELECTED)
        assert manager.transition_to(VoxaState.PREVIEW)
        assert manager.transition_to(VoxaState.APPROVED)
        assert manager.transition_to(VoxaState.WHATSAPP_READY)

    def test_cancelling_the_dialog_keeps_the_draft(self) -> None:
        manager = StateManager()
        _to_draft_ready(manager)

        assert manager.transition_to(VoxaState.RECIPIENT_SELECTED)
        assert manager.transition_to(VoxaState.PREVIEW)
        assert manager.transition_to(VoxaState.DRAFT_READY)

    def test_failed_hand_off_returns_to_editable_draft(self) -> None:
        manager = StateManager()
        _to_draft_ready(manager)

        assert manager.transition_to(VoxaState.RECIPIENT_SELECTED)
        assert manager.transition_to(VoxaState.PREVIEW)
        assert manager.transition_to(VoxaState.APPROVED)
        assert manager.transition_to(VoxaState.DRAFT_READY)

    def test_opened_whatsapp_can_start_a_new_session(self) -> None:
        manager = StateManager()
        _to_draft_ready(manager)

        assert manager.transition_to(VoxaState.RECIPIENT_SELECTED)
        assert manager.transition_to(VoxaState.PREVIEW)
        assert manager.transition_to(VoxaState.APPROVED)
        assert manager.transition_to(VoxaState.WHATSAPP_READY)
        assert manager.transition_to(VoxaState.IDLE)

    def test_approved_cannot_jump_to_sent(self) -> None:
        manager = StateManager()
        _to_draft_ready(manager)

        assert manager.transition_to(VoxaState.RECIPIENT_SELECTED)
        assert manager.transition_to(VoxaState.PREVIEW)
        assert manager.transition_to(VoxaState.APPROVED)
        assert manager.transition_to(VoxaState.SENT) is False


class TestWhatsAppPreviewDialog:
    """The approval dialog previews text and validates the phone field."""

    def test_message_and_defaults(self, qt_app) -> None:
        dialog = WhatsAppPreviewDialog("Hello there", prefer_desktop=True)
        try:
            assert dialog.message() == "Hello there"
            assert dialog.phone() == ""
            assert dialog.prefer_desktop() is True
            assert dialog.copy_only() is False
        finally:
            dialog.deleteLater()

    def test_copy_only_accepts_without_opening(self, qt_app) -> None:
        dialog = WhatsAppPreviewDialog("Hello")
        try:
            dialog._on_copy_only()
            assert dialog.result() == QDialog.Accepted
            assert dialog.copy_only() is True
        finally:
            dialog.deleteLater()

    def test_open_accepts_with_a_valid_number(self, qt_app) -> None:
        dialog = WhatsAppPreviewDialog("Hello")
        try:
            dialog._phone_edit.setText("+91 98765 43210")
            dialog._on_open()
            assert dialog.result() == QDialog.Accepted
            assert dialog.copy_only() is False
            assert dialog.phone() == "+91 98765 43210"
        finally:
            dialog.deleteLater()

    def test_invalid_number_keeps_the_dialog_open(
        self, qt_app, monkeypatch
    ) -> None:
        shown: list[tuple] = []
        monkeypatch.setattr(
            QMessageBox,
            "warning",
            lambda *args, **kwargs: shown.append(args),
        )

        dialog = WhatsAppPreviewDialog("Hello")
        try:
            dialog._phone_edit.setText("not a phone")
            dialog._on_open()
            assert shown, "the user must be warned about the bad number"
            assert dialog.result() != QDialog.Accepted
        finally:
            dialog.deleteLater()

    def test_desktop_preference_is_returned(self, qt_app) -> None:
        dialog = WhatsAppPreviewDialog("Hello", prefer_desktop=False)
        try:
            assert dialog.prefer_desktop() is False
            dialog._desktop_check.setChecked(True)
            assert dialog.prefer_desktop() is True
        finally:
            dialog.deleteLater()


class TestEditorHandOff:
    """The editor only emits a request; the controller owns the hand-off."""

    def test_prepare_emits_the_edited_text(self, qt_app) -> None:
        editor = EditorScreen()
        try:
            editor.set_transcription("raw text", "cleaned text")
            received: list[str] = []
            editor.whatsapp_requested.connect(received.append)

            editor._prepare_whatsapp()

            assert received == ["cleaned text"]
        finally:
            editor.deleteLater()

    def test_blank_editor_does_not_emit(self, qt_app, monkeypatch) -> None:
        shown: list[tuple] = []
        monkeypatch.setattr(
            QMessageBox,
            "warning",
            lambda *args, **kwargs: shown.append(args),
        )

        editor = EditorScreen()
        try:
            received: list[str] = []
            editor.whatsapp_requested.connect(received.append)

            editor._prepare_whatsapp()

            assert received == []
            assert shown
        finally:
            editor.deleteLater()


class _FakeDialog:
    """Stand-in for WhatsAppPreviewDialog in controller tests."""

    def __init__(self, result: int) -> None:
        self._result = result

    def exec(self) -> int:
        return self._result

    def phone(self) -> str:
        return ""

    def prefer_desktop(self) -> bool:
        return False

    def copy_only(self) -> bool:
        return False


class _FakeLauncher:
    def __init__(self, result: LaunchResult) -> None:
        self.result = result
        self.calls: list[tuple] = []

    def open(self, text, phone=None, *, prefer_desktop=None):
        self.calls.append((text, phone, prefer_desktop))
        return self.result


class TestControllerHandOff:
    """The controller drives the approval state machine and hand-off."""

    @staticmethod
    def _controller(qt_app):
        import app as app_module

        controller = app_module.VoxaApplication()
        controller._window = VoxaMainWindow()
        controller._screen = MainScreen()
        controller._window.set_central_widget(controller._screen)
        _to_draft_ready(controller._state)
        return controller, app_module

    def test_successful_open_reaches_whatsapp_ready(
        self, qt_app, monkeypatch
    ) -> None:
        controller, app_module = self._controller(qt_app)
        try:
            monkeypatch.setattr(
                app_module,
                "WhatsAppPreviewDialog",
                lambda *args, **kwargs: _FakeDialog(QDialog.Accepted),
            )
            launcher = _FakeLauncher(LaunchResult(True, "web", "https://x"))
            controller._whatsapp = launcher

            controller._open_whatsapp("Hello from VOXA")

            assert controller._state.current_state == VoxaState.WHATSAPP_READY
            assert launcher.calls == [("Hello from VOXA", None, False)]
        finally:
            controller._window.deleteLater()

    def test_cancelled_dialog_keeps_draft_editable(
        self, qt_app, monkeypatch
    ) -> None:
        controller, app_module = self._controller(qt_app)
        try:
            monkeypatch.setattr(
                app_module,
                "WhatsAppPreviewDialog",
                lambda *args, **kwargs: _FakeDialog(QDialog.Rejected),
            )
            launcher = _FakeLauncher(LaunchResult(True, "web", "https://x"))
            controller._whatsapp = launcher

            controller._open_whatsapp("Hello from VOXA")

            assert controller._state.current_state == VoxaState.DRAFT_READY
            assert launcher.calls == []
        finally:
            controller._window.deleteLater()

    def test_failed_open_falls_back_to_clipboard(
        self, qt_app, monkeypatch
    ) -> None:
        controller, app_module = self._controller(qt_app)
        try:
            monkeypatch.setattr(
                app_module,
                "WhatsAppPreviewDialog",
                lambda *args, **kwargs: _FakeDialog(QDialog.Accepted),
            )
            launcher = _FakeLauncher(
                LaunchResult(False, "web", None, "browser unavailable")
            )
            controller._whatsapp = launcher
            warnings: list[tuple] = []
            monkeypatch.setattr(
                QMessageBox,
                "warning",
                lambda *args, **kwargs: warnings.append(args),
            )

            controller._open_whatsapp("Hello from VOXA")

            assert controller._state.current_state == VoxaState.DRAFT_READY
            assert warnings, "the user should be told the hand-off failed"
            assert (
                QApplication.clipboard().text() == "Hello from VOXA"
            ), "the text must still be available via the clipboard"
        finally:
            controller._window.deleteLater()

    def test_hotkey_is_ignored_while_a_dialog_is_open(
        self, qt_app, monkeypatch
    ) -> None:
        controller, _ = self._controller(qt_app)
        try:
            monkeypatch.setattr(
                QApplication,
                "activeModalWidget",
                staticmethod(lambda: object()),
            )

            controller.toggle_recording()

            assert controller._state.current_state == VoxaState.DRAFT_READY
            assert controller._recorder.is_recording() is False
        finally:
            controller._window.deleteLater()

    def test_fast_mode_toggle_drops_the_loaded_model(
        self, qt_app, monkeypatch
    ) -> None:
        controller, app_module = self._controller(qt_app)
        try:
            monkeypatch.setattr(app_module, "save_settings", lambda _settings: None)
            monkeypatch.setattr(controller, "_start_model_warmup", lambda: None)
            controller._engine = object()

            controller._on_fast_mode_toggled(False)

            assert controller._settings["fast_mode"] is False
            assert controller._engine is None
        finally:
            controller._window.deleteLater()
