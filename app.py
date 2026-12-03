"""VOXA — Voice-to-WhatsApp Assistant.

Main entry point for the VOXA desktop application.

Pipeline:
    Ctrl+Shift+V  ->  record microphone  ->  Ctrl+Shift+V
                  ->  local Faster-Whisper transcription
                  ->  editable draft in the notepad-style editor

Nothing is uploaded: audio and text stay on this machine.  VOXA never sends
a message on its own — the user always reviews and sends it.

Usage:
    python app.py
"""

from __future__ import annotations

import atexit
import logging
import signal
import sys
import time
from typing import Optional

import numpy as np

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from voxa.audio.audio_processor import (
    TranscriptionResult,
    WhisperEngine,
    select_model,
)
from voxa.audio.microphone import get_default_microphone, get_microphones
from voxa.audio.recorder import AudioRecorder
from voxa.config.security_config import get_temp_dir
from voxa.config.settings import load_settings, save_settings
from voxa.core.shortcut_manager import ShortcutManager, create_shortcut_manager
from voxa.core.state_manager import StateManager, VoxaState
from voxa.ui.main_screen import MainScreen
from voxa.ui.main_window import VoxaMainWindow
from voxa.ui.whatsapp_dialog import WhatsAppPreviewDialog
from voxa.whatsapp.launcher import WhatsAppLauncher

logger = logging.getLogger(__name__)

# Minimum captured audio we bother transcribing (samples at 16 kHz).
MIN_SAMPLES_FOR_TRANSCRIPTION = int(0.3 * 16000)


def _setup_logging() -> None:
    """Configure application logging."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler(sys.stderr)],
    )
    logging.getLogger("faster_whisper").setLevel(logging.WARNING)
    logging.getLogger("PySide6").setLevel(logging.WARNING)


class TranscriptionWorker(QThread):
    """Runs Faster-Whisper off the GUI thread."""

    completed = Signal(object)  # TranscriptionResult

    def __init__(self, engine: WhisperEngine, audio, parent=None) -> None:
        super().__init__(parent)
        self._engine = engine
        self._audio = audio

    def run(self) -> None:  # noqa: D401 - Qt entry point
        try:
            result = self._engine.transcribe(self._audio)
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Transcription worker crashed")
            result = TranscriptionResult(success=False, error=str(exc))
        self.completed.emit(result)


class ModelWarmupWorker(QThread):
    """Load the Whisper model in the background so the first use is fast."""

    ready = Signal(bool)

    def __init__(self, engine: WhisperEngine, parent=None) -> None:
        super().__init__(parent)
        self._engine = engine

    def run(self) -> None:  # noqa: D401 - Qt entry point
        ok = self._engine.load_model()
        if ok:
            try:
                # A tiny silent decode initialises the compute kernels.
                self._engine.transcribe(np.zeros(8000, dtype=np.float32))
            except Exception:  # pragma: no cover - warm-up is best effort
                logger.debug("Model warm-up decode failed", exc_info=True)
        self.ready.emit(ok)


class VoxaApplication:
    """Owns the application state, audio pipeline and window."""

    def __init__(self) -> None:
        self._settings = load_settings()
        self._state = StateManager(VoxaState.IDLE)
        self._recorder = AudioRecorder(device=self._settings.get("audio_device"))
        self._engine: Optional[WhisperEngine] = None
        self._worker: Optional[TranscriptionWorker] = None
        self._whatsapp = WhatsAppLauncher()
        self._warmup: Optional[ModelWarmupWorker] = None
        self._pending_warmup = False
        self._transcription_started: Optional[float] = None

        self._window: Optional[VoxaMainWindow] = None
        self._screen: Optional[MainScreen] = None
        self._shortcuts: Optional[ShortcutManager] = None

        self._level_timer = QTimer()
        self._level_timer.setInterval(80)
        self._level_timer.timeout.connect(self._update_level)

        self._shutting_down = False

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------

    def build(self, qt_app: QApplication) -> None:
        """Create the window, wire signals and register the global hotkey."""
        self._window = VoxaMainWindow()
        self._screen = MainScreen()
        self._window.set_central_widget(self._screen)

        # Microphone selection
        self._refresh_devices()
        self._screen.device_changed.connect(self._on_device_changed)
        self._screen.refresh_clicked.connect(self._refresh_devices)
        self._screen.monitor_toggled.connect(self._on_monitor_toggled)
        self._screen.record_clicked.connect(self.toggle_recording)
        self._screen.fast_mode_toggled.connect(self._on_fast_mode_toggled)
        self._screen.set_fast_mode(bool(self._settings.get("fast_mode", True)))

        # Editor feedback
        self._screen.editor.text_copied.connect(
            lambda: self._window.update_status("Transcription copied to clipboard")
        )
        self._screen.editor.whatsapp_requested.connect(self._open_whatsapp)

        # State -> UI
        self._state.add_observer(self._on_state_change)

        # Global hotkey
        self._shortcuts = create_shortcut_manager()
        self._shortcuts.install(qt_app)
        self._shortcuts.shortcut_pressed.connect(self.toggle_recording)

        registered = self._shortcuts.is_registered()
        self._screen.set_hotkey_registered(registered)
        if registered:
            self._window.update_status("VOXA Ready — press Ctrl+Shift+V to record")
        else:
            self._window.update_status(
                "Ctrl+Shift+V unavailable — another app may use it; use the button"
            )

        self._screen.set_state(VoxaState.IDLE)
        self._window.show()

        # Hide the first-use model load behind the window appearing.
        self._start_model_warmup()

        logger.info("VOXA ready (state=%s, hotkey=%s)",
                    self._state.current_state.name,
                    "registered" if registered else "unavailable")

    # ------------------------------------------------------------------
    # Device handling
    # ------------------------------------------------------------------

    def _refresh_devices(self) -> None:
        """Rescan microphones and populate the selector."""
        devices = get_microphones()
        default = get_default_microphone()

        saved = self._settings.get("audio_device")
        selected = saved if isinstance(saved, int) else (
            default.index if default is not None else None
        )

        was_monitoring = self._recorder.is_monitoring()
        if was_monitoring:
            self._recorder.stop_monitor()

        self._screen.populate_devices(devices, selected)

        # Keep the recorder in sync with what the combo box now shows.
        self._recorder.set_device(self._screen.current_device())

        if was_monitoring and self._recorder.start_monitor():
            self._level_timer.start()

        logger.info("Detected %d input device(s)", len(devices))

    def _on_device_changed(self, device) -> None:
        """Apply a microphone selection and remember it."""
        was_monitoring = self._recorder.is_monitoring()
        if was_monitoring:
            self._recorder.stop_monitor()

        if not self._recorder.set_device(device):
            if was_monitoring:
                self._recorder.start_monitor()
            self._window.update_status("Stop the current recording to change microphone")
            return

        self._settings["audio_device"] = device
        try:
            save_settings(self._settings)
        except Exception:
            pass

        logger.info("Microphone selected: %r", device)

        if was_monitoring:
            # Re-open the meter on the newly selected device.
            if self._recorder.start_monitor():
                self._window.update_status("Microphone changed — test again")
            else:
                self._screen.set_monitoring(False)
                self._level_timer.stop()
                self._window.update_status("Could not open the selected microphone")
        else:
            self._window.update_status("Microphone changed")

    def _on_monitor_toggled(self, enabled: bool) -> None:
        """Start/stop the live level meter."""
        if enabled:
            if self._state.current_state == VoxaState.RECORDING:
                self._screen.set_monitoring(False)
                return

            self._recorder.set_device(self._screen.current_device())
            if self._recorder.start_monitor():
                self._level_timer.start()
                self._screen.set_monitoring(True)
                self._window.update_status(
                    "Listening for input — speak to test your microphone"
                )
            else:
                self._screen.set_monitoring(False)
                self._window.update_status(
                    "Could not open that microphone — try another device"
                )
        else:
            self._recorder.stop_monitor()
            if self._state.current_state != VoxaState.RECORDING:
                self._level_timer.stop()
                self._screen.set_level(0.0)
            self._window.update_status("Microphone test stopped")

    def _update_level(self) -> None:
        self._screen.set_level(self._recorder.get_level())

    # ------------------------------------------------------------------
    # Recording control
    # ------------------------------------------------------------------

    def toggle_recording(self) -> None:
        """Start or stop recording — used by both the button and hotkey."""
        if QApplication.activeModalWidget() is not None:
            # A dialog (for example the WhatsApp approval preview) owns the
            # interaction right now; the global hotkey must not start a
            # recording behind it.
            logger.debug("Ignoring recording toggle while a modal dialog is open")
            return

        state = self._state.current_state

        if state == VoxaState.RECORDING:
            self._stop_recording()
            return

        if state == VoxaState.PROCESSING:
            self._window.update_status("Still transcribing — please wait…")
            return

        if state == VoxaState.ERROR:
            self._state.transition_to(VoxaState.IDLE)

        if self._state.current_state != VoxaState.IDLE:
            if not self._state.transition_to(VoxaState.IDLE):
                self._state.set_state(VoxaState.IDLE)

        self._start_recording()

    def _start_recording(self) -> None:
        """Open the microphone and begin capturing."""
        # Release the monitor stream: only one stream per device.
        self._recorder.stop_monitor()
        self._screen.set_monitoring(False)

        if not self._state.transition_to(VoxaState.RECORDING):
            self._window.update_status("Cannot start recording right now")
            return

        self._recorder.set_device(self._screen.current_device())
        result = self._recorder.start()

        if not result.success:
            self._state.transition_to(VoxaState.IDLE)
            self._window.update_status(f"Could not start microphone: {result.error}")
            logger.error("Microphone start failed: %s", result.error)
            QMessageBox.warning(
                self._window,
                "Microphone unavailable",
                "VOXA could not open the selected microphone.\n\n"
                f"{result.error}\n\n"
                "Try:\n"
                "  • choosing another device in the Microphone list\n"
                "  • closing apps that may hold the device exclusively\n"
                "  • checking Windows Settings → Privacy → Microphone",
            )
            return

        self._level_timer.start()
        self._window.update_status(
            "Recording — press Ctrl+Shift+V (or the button) to stop"
        )

    def _stop_recording(self) -> None:
        """Stop capturing and start transcription."""
        self._level_timer.stop()
        self._screen.set_level(0.0)

        result = self._recorder.stop()

        if not self._state.transition_to(VoxaState.PROCESSING):
            logger.warning("Could not transition to PROCESSING")

        if not result.success:
            self._state.transition_to(VoxaState.ERROR)
            self._window.update_status(f"Could not stop recording: {result.error}")
            return

        audio = result.audio_data if result.audio_data is not None else None
        if audio is None or audio.size < MIN_SAMPLES_FOR_TRANSCRIPTION:
            self._state.transition_to(VoxaState.IDLE)
            self._window.update_status(
                "No audio captured — try “Test mic”, another device, or speak louder"
            )
            return

        if result.peak <= 0.0001:
            self._state.transition_to(VoxaState.IDLE)
            self._window.update_status(
                "The microphone recorded silence — pick another device in the list"
            )
            return

        self._window.update_status(
            f"Transcribing {result.duration:.1f}s of audio…"
        )
        self._start_transcription(audio)

    def _start_transcription(self, audio) -> None:
        """Run Whisper in a background thread."""
        engine = self._get_engine()

        self._transcription_started = time.perf_counter()
        worker = TranscriptionWorker(engine, audio)
        self._worker = worker
        worker.completed.connect(self._on_transcription_finished)
        worker.finished.connect(self._on_worker_finished)
        worker.start()

    def _on_worker_finished(self) -> None:
        """Release the transcription thread once it has fully stopped."""
        worker = self._worker
        self._worker = None
        if worker is not None:
            worker.deleteLater()

    def _get_engine(self) -> WhisperEngine:
        """Create the Whisper engine from settings (lazily)."""
        if self._engine is None:
            language = self._settings.get("language", "en")
            fast_mode = bool(self._settings.get("fast_mode", True))
            model_size = select_model(
                self._settings.get("model", "small"),
                language,
                fast_mode,
            )
            self._engine = WhisperEngine(
                model_size=model_size,
                device=self._settings.get("device", "cpu"),
                compute_type=self._settings.get("compute_type", "int8"),
                language=language,
                beam_size=int(self._settings.get("beam_size", 1)),
            )
            logger.info(
                "Using Whisper model '%s' (fast_mode=%s, beam_size=%s)",
                model_size,
                fast_mode,
                self._engine.beam_size,
            )
        return self._engine

    def _start_model_warmup(self) -> None:
        """Preload the speech model without blocking the window."""
        if self._shutting_down:
            return
        if self._warmup is not None:
            self._pending_warmup = True
            return

        worker = ModelWarmupWorker(self._get_engine())
        self._warmup = worker
        worker.ready.connect(self._on_warmup_ready)
        worker.finished.connect(lambda w=worker: self._on_warmup_finished(w))
        worker.start()

    def _on_warmup_ready(self, ok: bool) -> None:
        if ok:
            logger.info("Speech model preloaded and ready")
        else:
            logger.warning(
                "Speech model could not be preloaded; it will load on first use"
            )

    def _on_warmup_finished(self, worker) -> None:
        if worker is self._warmup:
            self._warmup = None
        worker.deleteLater()

        if self._pending_warmup:
            self._pending_warmup = False
            self._start_model_warmup()

    def _on_fast_mode_toggled(self, enabled: bool) -> None:
        """Switch between the fast and accurate model for the next recording."""
        self._settings["fast_mode"] = bool(enabled)
        try:
            save_settings(self._settings)
        except Exception:
            pass

        # Drop the current model; the next transcription (or the warm-up
        # below) loads the one that matches the new mode.
        self._engine = None
        if self._warmup is not None:
            self._pending_warmup = True
        else:
            self._start_model_warmup()

        mode = "on" if enabled else "off"
        self._window.update_status(
            f"Fast mode {mode} — the new speech model is loading"
        )
        logger.info("Fast mode %s", mode)

    def _on_transcription_finished(self, result: TranscriptionResult) -> None:
        """Display a finished transcription."""
        if self._window is None or self._screen is None:
            return

        if not result.success:
            self._state.transition_to(VoxaState.ERROR)
            self._window.update_status(
                f"Transcription failed: {result.error or 'unknown error'}"
            )
            logger.error("Transcription failed: %s", result.error)
            return

        text = (result.text or "").strip()
        if not text:
            self._state.transition_to(VoxaState.IDLE)
            self._window.update_status(
                "No speech detected — check the microphone level and try again"
            )
            return

        try:
            self._screen.editor.set_transcription(result.text, result.cleaned_text)
        except Exception:
            logger.exception("Could not display transcription in the editor")

        if not self._state.transition_to(VoxaState.DRAFT_READY):
            self._state.set_state(VoxaState.DRAFT_READY)

        self._screen.editor.text_edit.setFocus()

        elapsed = None
        if self._transcription_started is not None:
            elapsed = time.perf_counter() - self._transcription_started
            self._transcription_started = None

        if elapsed is not None:
            self._window.update_status(
                f"Transcription ready in {elapsed:.1f}s — review and edit"
            )
        else:
            self._window.update_status(
                "Transcription ready — review and edit, then open WhatsApp"
            )
        logger.info(
            "Transcription ready (%d chars, %.1fs audio, %.2fs total)",
            len(text), result.duration or 0.0, elapsed or 0.0,
        )

    # ------------------------------------------------------------------
    # WhatsApp hand-off
    # ------------------------------------------------------------------

    def _open_whatsapp(self, text: str) -> None:
        """Ask for approval, then prefill WhatsApp — never send.

        The user always presses Send inside WhatsApp.  If the desktop app
        and the browser both fail, the text is copied to the clipboard and
        the draft stays editable.
        """
        if self._window is None or self._screen is None:
            return

        text = (text or "").strip()
        if not text:
            self._window.update_status("There is no text to send")
            return

        state = self._state.current_state
        if state not in (
            VoxaState.DRAFT_READY,
            VoxaState.EDITING,
            VoxaState.WHATSAPP_READY,
        ):
            self._window.update_status(
                "Record and review a transcription before opening WhatsApp"
            )
            return

        if state != VoxaState.DRAFT_READY:
            self._state.transition_to(VoxaState.DRAFT_READY)

        if not self._state.transition_to(VoxaState.RECIPIENT_SELECTED):
            self._window.update_status("Cannot prepare WhatsApp right now")
            return

        self._state.transition_to(VoxaState.PREVIEW)

        dialog = WhatsAppPreviewDialog(
            text,
            prefer_desktop=True,
            parent=self._window,
        )

        if dialog.exec() != QDialog.Accepted:
            self._state.transition_to(VoxaState.DRAFT_READY)
            self._window.update_status("WhatsApp cancelled — the draft was kept")
            return

        preference = dialog.prefer_desktop()

        if dialog.copy_only():
            QApplication.clipboard().setText(text)
            self._state.transition_to(VoxaState.DRAFT_READY)
            self._window.update_status(
                "Copied — paste it into a chat in WhatsApp yourself"
            )
            return

        if not self._state.transition_to(VoxaState.APPROVED):
            logger.warning("Could not transition to APPROVED for WhatsApp hand-off")

        result = self._whatsapp.open(
            text,
            dialog.phone() or None,
            prefer_desktop=preference,
        )

        if result.success:
            self._state.transition_to(VoxaState.WHATSAPP_READY)
            target = (
                "WhatsApp Desktop"
                if result.method == "desktop"
                else "WhatsApp Web"
            )
            self._window.update_status(
                f"Opened {target} — press Send there when you are ready"
            )
            logger.info("WhatsApp hand-off opened via %s", result.method)
            return

        # Failure: keep the draft and offer the clipboard as a fallback.
        self._state.transition_to(VoxaState.DRAFT_READY)
        QApplication.clipboard().setText(text)
        logger.warning("WhatsApp hand-off failed: %s", result.error)
        self._window.update_status(
            "Could not open WhatsApp — the text was copied to the clipboard"
        )
        QMessageBox.warning(
            self._window,
            "Could not open WhatsApp",
            f"VOXA could not open WhatsApp.\n\n{result.error}\n\n"
            "Your text has been copied to the clipboard, so you can paste "
            "it into a chat yourself.",
        )

    # ------------------------------------------------------------------
    # State -> UI
    # ------------------------------------------------------------------

    def _on_state_change(self, old_state: VoxaState, new_state: VoxaState) -> None:
        if self._screen is not None:
            self._screen.set_state(new_state)

        messages = {
            VoxaState.IDLE: "VOXA Ready — press Ctrl+Shift+V to record",
            VoxaState.RECORDING: "Recording — press Ctrl+Shift+V to stop",
            VoxaState.PROCESSING: "Transcribing locally…",
            VoxaState.DRAFT_READY: "Transcription ready — review and edit",
            VoxaState.EDITING: "Editing transcription",
            VoxaState.ERROR: "Error — press Ctrl+Shift+V to try again",
            VoxaState.RECIPIENT_SELECTED: "Choose the recipient in the approval dialog",
            VoxaState.PREVIEW: "Review the message before opening WhatsApp",
            VoxaState.APPROVED: "Opening WhatsApp…",
            VoxaState.WHATSAPP_READY: "WhatsApp opened — press Send there",
            VoxaState.SENT: "Message sent",
            VoxaState.CANCELLED: "Cancelled — the draft was kept",
        }
        if new_state in messages and self._window is not None:
            self._window.update_status(messages[new_state])

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------

    def shutdown(self) -> None:
        """Release audio devices and the global hotkey."""
        if self._shutting_down:
            return
        self._shutting_down = True

        self._level_timer.stop()

        warmup = self._warmup
        if warmup is not None and warmup.isRunning():
            if not warmup.wait(8000):
                logger.warning("Model warm-up still running at shutdown; stopping it")
                warmup.terminate()
                warmup.wait(2000)
        self._warmup = None

        try:
            self._recorder.cleanup()
        except Exception:
            pass

        worker = self._worker
        if worker is not None and worker.isRunning():
            if not worker.wait(8000):
                logger.warning("Transcription still running at shutdown; terminating")
                worker.terminate()
                worker.wait(2000)
        self._worker = None

        if self._shortcuts is not None:
            try:
                self._shortcuts.cleanup()
            except Exception:
                pass

        try:
            temp_dir = get_temp_dir()
            if temp_dir.exists():
                import shutil

                shutil.rmtree(temp_dir, ignore_errors=True)
        except Exception:
            pass

        logger.info("VOXA shutdown complete")


def run_application() -> int:
    """Start VOXA and run the Qt event loop."""
    _setup_logging()
    logger.info("VOXA application starting…")

    qt_app = QApplication.instance()
    if qt_app is None:
        qt_app = QApplication(sys.argv)

    qt_app.setApplicationName("VOXA")
    qt_app.setApplicationVersion("0.1.0")
    qt_app.setOrganizationName("VOXA Project")

    app = VoxaApplication()
    app.build(qt_app)

    # Make Ctrl+C work while the Qt event loop owns the main thread.
    keepalive = QTimer()
    keepalive.start(250)
    keepalive.timeout.connect(lambda: None)

    def _on_sigint(_signum, _frame) -> None:
        logger.info("Interrupt received — shutting down")
        qt_app.quit()

    try:
        signal.signal(signal.SIGINT, _on_sigint)
    except (ValueError, OSError):  # pragma: no cover
        pass

    atexit.register(app.shutdown)

    exit_code = qt_app.exec()
    app.shutdown()

    logger.info("VOXA exiting with code %s", exit_code)
    return exit_code


if __name__ == "__main__":
    sys.exit(run_application())
