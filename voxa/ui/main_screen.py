"""VOXA Main Screen.

The primary workspace shown inside the main window.  It contains:

- Application state indicator.
- Microphone selector plus a live input-level meter ("Test mic").
- A large record / stop button (the same action as Ctrl+Shift+V).
- The notepad-style transcription editor.

The screen is intentionally free of audio logic: it emits signals and the
application controller decides what to do.
"""

from __future__ import annotations

import logging
import math
from typing import Iterable, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from voxa.core.state_manager import VoxaState
from voxa.ui.editor_screen import EditorScreen

logger = logging.getLogger(__name__)


class MainScreen(QWidget):
    """Central workspace for recording and editing transcriptions."""

    record_clicked = Signal()
    monitor_toggled = Signal(bool)
    device_changed = Signal(object)   # int device index, or None for default
    refresh_clicked = Signal()
    fast_mode_toggled = Signal(bool)

    # Colours for the record button in each state
    _COLOR_RECORD = "#2e7d32"
    _COLOR_RECORD_HOVER = "#256428"
    _COLOR_STOP = "#c62828"
    _COLOR_STOP_HOVER = "#a31f1f"
    _COLOR_BUSY = "#555555"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._state = VoxaState.IDLE
        self._hotkey_registered = True

        self._setup_ui()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(10)

        # --- Header -----------------------------------------------------
        header = QHBoxLayout()

        title = QLabel("VOXA")
        title.setStyleSheet("font-size: 22px; font-weight: 700; color: #ffffff;")
        header.addWidget(title)

        subtitle = QLabel("Voice → text, processed locally")
        subtitle.setStyleSheet("font-size: 12px; color: #8a8a8a; padding-top: 6px;")
        header.addWidget(subtitle)

        header.addStretch(1)

        self.state_label = QLabel("Idle")
        self.state_label.setStyleSheet(
            "font-size: 13px; font-weight: 600; color: #88c0d0; "
            "padding: 4px 10px; background-color: #303030; border-radius: 10px;"
        )
        header.addWidget(self.state_label)

        layout.addLayout(header)

        # --- Microphone selector ---------------------------------------
        mic_row = QHBoxLayout()
        mic_row.setSpacing(8)

        mic_label = QLabel("Microphone:")
        mic_label.setStyleSheet("color: #cccccc;")
        mic_row.addWidget(mic_label)

        self.device_combo = QComboBox()
        self.device_combo.setMinimumWidth(360)
        self.device_combo.setToolTip(
            "Choose the microphone VOXA records from. "
            "If you use another app (e.g. a meeting), pick the same device."
        )
        self.device_combo.currentIndexChanged.connect(self._on_combo_changed)
        mic_row.addWidget(self.device_combo, 1)

        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.setToolTip("Re-scan for microphones")
        self.refresh_btn.clicked.connect(self.refresh_clicked.emit)
        mic_row.addWidget(self.refresh_btn)

        self.monitor_btn = QPushButton("Test mic")
        self.monitor_btn.setCheckable(True)
        self.monitor_btn.setToolTip("Show the live input level without recording")
        self.monitor_btn.toggled.connect(self._on_monitor_clicked)
        mic_row.addWidget(self.monitor_btn)

        layout.addLayout(mic_row)

        # --- Level meter ------------------------------------------------
        level_row = QHBoxLayout()
        level_row.setSpacing(8)

        level_label = QLabel("Input level:")
        level_label.setStyleSheet("color: #cccccc;")
        level_row.addWidget(level_label)

        self.level_bar = QProgressBar()
        self.level_bar.setRange(0, 100)
        self.level_bar.setValue(0)
        self.level_bar.setTextVisible(False)
        self.level_bar.setFixedHeight(12)
        self.level_bar.setStyleSheet(
            "QProgressBar { background-color: #2b2b2b; border: 1px solid #444; border-radius: 6px; }"
            "QProgressBar::chunk { background-color: #2ecc71; border-radius: 5px; }"
        )
        level_row.addWidget(self.level_bar, 1)

        self.level_hint = QLabel(
            "Tip: click “Test mic”, speak, and the bar should move."
        )
        self.level_hint.setStyleSheet("font-size: 11px; color: #8a8a8a;")
        layout.addLayout(level_row)
        layout.addWidget(self.level_hint)

        # --- Record button ---------------------------------------------
        self.record_btn = QPushButton("●  Start recording   (Ctrl+Shift+V)")
        self.record_btn.setMinimumHeight(50)
        self.record_btn.setCursor(Qt.PointingHandCursor)
        self.record_btn.clicked.connect(self.record_clicked.emit)
        layout.addWidget(self.record_btn)

        # --- Speed / quality -------------------------------------------
        options_row = QHBoxLayout()
        self.fast_mode_check = QCheckBox("Fast mode — quicker transcription")
        self.fast_mode_check.setToolTip(
            "Uses the smaller base.en model: about 2-3x faster, slightly less "
            "accurate on difficult audio. Turn it off to use the configured "
            "model for maximum accuracy."
        )
        self.fast_mode_check.toggled.connect(self.fast_mode_toggled.emit)
        options_row.addWidget(self.fast_mode_check)
        options_row.addStretch(1)
        layout.addLayout(options_row)

        # --- Editor -----------------------------------------------------
        self.editor = EditorScreen()
        layout.addWidget(self.editor, 1)

        self._apply_record_button_style()

    # ------------------------------------------------------------------
    # Public API used by the application controller
    # ------------------------------------------------------------------

    def set_state(self, state: VoxaState) -> None:
        """Update the state badge and the record button for ``state``."""
        self._state = state
        self.state_label.setText(state.name.replace("_", " ").title())

        if state == VoxaState.RECORDING:
            self.state_label.setStyleSheet(
                "font-size: 13px; font-weight: 600; color: #ff8a80; "
                "padding: 4px 10px; background-color: #402020; border-radius: 10px;"
            )
            self.record_btn.setText("■  Stop & transcribe   (Ctrl+Shift+V)")
            self.record_btn.setEnabled(True)
        elif state == VoxaState.PROCESSING:
            self.state_label.setStyleSheet(
                "font-size: 13px; font-weight: 600; color: #ffd54f; "
                "padding: 4px 10px; background-color: #403a20; border-radius: 10px;"
            )
            self.record_btn.setText("…  Transcribing…")
            self.record_btn.setEnabled(False)
        elif state == VoxaState.ERROR:
            self.state_label.setStyleSheet(
                "font-size: 13px; font-weight: 600; color: #ff8a80; "
                "padding: 4px 10px; background-color: #402020; border-radius: 10px;"
            )
            self.record_btn.setText("●  Try again   (Ctrl+Shift+V)")
            self.record_btn.setEnabled(True)
        elif state == VoxaState.DRAFT_READY:
            self.state_label.setStyleSheet(
                "font-size: 13px; font-weight: 600; color: #8fbc8f; "
                "padding: 4px 10px; background-color: #203a20; border-radius: 10px;"
            )
            self.record_btn.setText("●  Record again   (Ctrl+Shift+V)")
            self.record_btn.setEnabled(True)
        elif state == VoxaState.WHATSAPP_READY:
            self.state_label.setStyleSheet(
                "font-size: 13px; font-weight: 600; color: #8fbc8f; "
                "padding: 4px 10px; background-color: #203a20; border-radius: 10px;"
            )
            self.record_btn.setText("●  New recording   (Ctrl+Shift+V)")
            self.record_btn.setEnabled(True)
        else:  # IDLE and everything else
            self.state_label.setStyleSheet(
                "font-size: 13px; font-weight: 600; color: #88c0d0; "
                "padding: 4px 10px; background-color: #303030; border-radius: 10px;"
            )
            self.record_btn.setText("●  Start recording   (Ctrl+Shift+V)")
            self.record_btn.setEnabled(True)

        self._apply_record_button_style()

        # The model can only be swapped between recordings.
        self.fast_mode_check.setEnabled(
            state not in (VoxaState.RECORDING, VoxaState.PROCESSING)
        )

    def set_fast_mode(self, enabled: bool) -> None:
        """Reflect the saved fast-mode preference without re-emitting."""
        self.fast_mode_check.blockSignals(True)
        self.fast_mode_check.setChecked(bool(enabled))
        self.fast_mode_check.blockSignals(False)

    def set_level(self, rms: float) -> None:
        """Update the level meter from an RMS value in the 0.0-1.0 range."""
        if rms <= 0.0:
            percent = 0
        else:
            # Map -60 dBFS .. 0 dBFS to 0..100 for a useful visual range.
            db = 20.0 * math.log10(max(rms, 1e-9))
            percent = int(max(0.0, min(100.0, (db + 60.0) / 60.0 * 100.0)))
        self.level_bar.setValue(percent)

    def set_monitoring(self, active: bool) -> None:
        """Reflect the monitor state on the 'Test mic' button."""
        self.monitor_btn.blockSignals(True)
        self.monitor_btn.setChecked(active)
        self.monitor_btn.setText("Stop test" if active else "Test mic")
        self.monitor_btn.blockSignals(False)
        if not active:
            self.set_level(0.0)

    def is_monitoring(self) -> bool:
        """Return True if the user has the level meter enabled."""
        return self.monitor_btn.isChecked()

    def populate_devices(self, devices: Iterable, selected_index: Optional[int] = None) -> None:
        """Fill the microphone combo box.

        Args:
            devices: Iterable of MicrophoneInfo objects.
            selected_index: Device index to select, or None for the default.
        """
        devices = list(devices)
        self.device_combo.blockSignals(True)
        self.device_combo.clear()

        default_index = None
        for device in devices:
            label = f"{device.name.strip() or 'Microphone'}  (#{device.index})"
            self.device_combo.addItem(label, int(device.index))
            if default_index is None:
                default_index = int(device.index)

        target = selected_index if selected_index is not None else default_index
        if target is not None:
            position = self.device_combo.findData(int(target))
            if position >= 0:
                self.device_combo.setCurrentIndex(position)

        self.device_combo.blockSignals(False)

        if not devices:
            self.device_combo.addItem("No microphone detected", None)
            self.level_hint.setText(
                "No microphone found. Check Windows Sound settings and permissions."
            )
        else:
            self.level_hint.setText(
                "Tip: click “Test mic”, speak, and the bar should move."
            )

    def current_device(self) -> Optional[int]:
        """Return the selected device index (None means system default)."""
        data = self.device_combo.currentData()
        return int(data) if data is not None else None

    def set_hotkey_registered(self, registered: bool) -> None:
        """Show a warning if the global shortcut could not be registered."""
        self._hotkey_registered = registered
        if not registered:
            self.level_hint.setText(
                "⚠ Ctrl+Shift+V could not be registered (another app may use it). "
                "Use the button above instead."
            )
            self.level_hint.setStyleSheet("font-size: 11px; color: #ff8a80;")
        else:
            self.level_hint.setStyleSheet("font-size: 11px; color: #8a8a8a;")

    # ------------------------------------------------------------------
    # Internal slots
    # ------------------------------------------------------------------

    def _on_combo_changed(self, _index: int) -> None:
        self.device_changed.emit(self.current_device())

    def _on_monitor_clicked(self, checked: bool) -> None:
        self.monitor_toggled.emit(checked)

    def _apply_record_button_style(self) -> None:
        if self._state == VoxaState.RECORDING:
            base, hover = self._COLOR_STOP, self._COLOR_STOP_HOVER
        elif self._state == VoxaState.PROCESSING:
            base, hover = self._COLOR_BUSY, self._COLOR_BUSY
        else:
            base, hover = self._COLOR_RECORD, self._COLOR_RECORD_HOVER

        self.record_btn.setStyleSheet(
            f"QPushButton {{ background-color: {base}; color: white; "
            f"font-size: 16px; font-weight: 600; border-radius: 8px; }}"
            f"QPushButton:hover {{ background-color: {hover}; }}"
            f"QPushButton:disabled {{ background-color: {self._COLOR_BUSY}; color: #bbbbbb; }}"
        )
