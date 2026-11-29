"""VOXA Editor Screen.

The notepad-style editor screen for VOXA where transcriptions appear
and can be reviewed and edited.

Features:
- Large editable text area.
- Original transcription display.
- Cleaned transcription display.
- Copy button.
- Clear button.
- Undo and redo.
- Prepare WhatsApp button.
"""

from __future__ import annotations

import logging
from typing import Optional, Callable

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTextEdit, QPushButton,
    QLabel, QFrame, QSizePolicy, QMessageBox, QApplication
)
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QFont, QClipboard

from voxa.core.state_manager import VoxaState
from voxa.editor.draft_manager import DraftManager, DraftCommand


logger = logging.getLogger(__name__)


class EditorScreen(QWidget):
    """The notepad-style editor screen for VOXA.

    Features:
    - Large editable text area displaying the transcription.
    - Original and cleaned transcription labels.
    - Buttons: Copy, Clear, Undo, Redo, Prepare WhatsApp.
    - Undo/redo support via DraftManager.
    - Integration with the application state machine.
    """

    # Signals for communication with main application
    draft_ready = Signal()  # Emitted when draft is ready for preview
    text_copied = Signal()  # Emitted when text is copied to clipboard
    draft_cleared = Signal()  # Emitted when draft is cleared

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        # Initialize draft manager
        self._draft_manager = DraftManager()

        # Connect draft manager signals
        self._draft_manager.text_changed.connect(self._on_text_changed)
        self._draft_manager.undo_enabled.connect(self._set_undo_state)
        self._draft_manager.redo_enabled.connect(self._set_redo_state)

        # Internal state
        self._original_transcription: str = ""
        self._cleaned_transcription: str = ""
        # Guard against feedback loops between QTextEdit and DraftManager
        self._updating: bool = False

        # UI setup
        self._setup_ui()

        # Set focus to the text editor
        self.text_edit.setFocus()

    def _setup_ui(self) -> None:
        """Set up the user interface components."""
        # Main layout
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        # --- Transcription display area ---
        # Frame for transcription labels
        label_frame = QFrame()
        label_frame.setFrameStyle(QFrame.StyledPanel)
        label_frame.setStyleSheet(
            "QFrame { background-color: #353535; border-radius: 5px; }"
        )
        label_layout = QVBoxLayout(label_frame)
        label_layout.setContentsMargins(10, 10, 10, 10)
        label_layout.setSpacing(5)

        # Original transcription label
        self._label_original = QLabel("Original Transcription")
        self._label_original.setStyleSheet(
            "QLabel { color: #88c0d0; font-weight: bold; font-size: 14px; }"
        )
        self._label_original.setTextInteractionFlags(Qt.TextSelectableByMouse)
        label_layout.addWidget(self._label_original)

        # Cleaned transcription label
        self._label_cleaned = QLabel("Cleaned Transcription")
        self._label_cleaned.setStyleSheet(
            "QLabel { color: #8fbc8f; font-weight: bold; font-size: 14px; }"
        )
        self._label_cleaned.setTextInteractionFlags(Qt.TextSelectableByMouse)
        label_layout.addWidget(self._label_cleaned)

        main_layout.addWidget(label_frame)

        # --- Text editor area ---
        self._label_info = QLabel("No transcription yet. Press Ctrl+Shift+V to record.")
        self._label_info.setAlignment(Qt.AlignCenter)
        self._label_info.setStyleSheet(
            "QLabel { color: #555555; font-size: 14px; min-height: 50px; }"
        )
        main_layout.addWidget(self._label_info, 0)  # Stretch factor 0

        # Text edit area - main transcription editor
        self.text_edit = QTextEdit()
        self.text_edit.setPlaceholderText("Transcription will appear here...")
        self.text_edit.setMinimumHeight(200)
        self.text_edit.setFont(QFont("Segoe UI", 12))
        self.text_edit.textChanged.connect(self._on_text_edited)
        main_layout.addWidget(self.text_edit, 1)  # Stretch factor 1

        # --- Draft info bar ---
        self._info_bar = QLabel()
        self._info_bar.setStyleSheet(
            "QLabel { color: #777777; font-size: 12px; padding: 5px; background-color: #303030; border-radius: 3px; }"
        )
        main_layout.addWidget(self._info_bar)

        # --- Button bar ---
        button_layout = QHBoxLayout()
        button_layout.setSpacing(10)

        # Copy button
        self._btn_copy = QPushButton("Copy")
        self._btn_copy.setMinimumHeight(35)
        self._btn_copy.clicked.connect(self._copy_text)
        self._btn_copy.setEnabled(False)
        button_layout.addWidget(self._btn_copy)

        # Clear button
        self._btn_clear = QPushButton("Clear")
        self._btn_clear.setMinimumHeight(35)
        self._btn_clear.clicked.connect(self._clear_draft)
        self._btn_clear.setEnabled(False)
        button_layout.addWidget(self._btn_clear)

        # Undo button
        self._btn_undo = QPushButton("Undo")
        self._btn_undo.setMinimumHeight(35)
        self._btn_undo.clicked.connect(self._undo)
        self._btn_undo.setEnabled(False)
        button_layout.addWidget(self._btn_undo)

        # Redo button
        self._btn_redo = QPushButton("Redo")
        self._btn_redo.setMinimumHeight(35)
        self._btn_redo.clicked.connect(self._redo)
        self._btn_redo.setEnabled(False)
        button_layout.addWidget(self._btn_redo)

        # Prepare WhatsApp button
        self._btn_prepare = QPushButton("Prepare WhatsApp")
        self._btn_prepare.setMinimumHeight(35)
        self._btn_prepare.setStyleSheet(
            "QPushButton { background-color: #0969da; color: white; font-weight: bold; }"
            "QPushButton:hover { background-color: #085acc; }"
        )
        self._btn_prepare.clicked.connect(self._prepare_whatsapp)
        self._btn_prepare.setEnabled(False)
        button_layout.addWidget(self._btn_prepare)

        main_layout.addLayout(button_layout)

        # Set default text
        self._update_display("", "", "")

    def _on_text_edited(self) -> None:
        """Handle text editor content changes."""
        if self._updating:
            return
        current = self.text_edit.toPlainText()
        self._draft_manager.current_text = current
        self._update_button_states()

    def _copy_text(self) -> None:
        """Copy the current text to clipboard."""
        text = self.text_edit.toPlainText()
        if text.strip():
            clipboard: QClipboard = QApplication.clipboard()
            clipboard.setText(text)
            self.text_copied.emit()
            logger.info("Text copied to clipboard")

    def _clear_draft(self) -> None:
        """Clear the draft and reset the editor."""
        reply = QMessageBox.question(
            self,
            "Clear Draft",
            "Are you sure you want to clear the transcription?\nThis cannot be undone.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self._draft_manager.current_text = ""
            self._clear_display()
            self.draft_cleared.emit()
            logger.info("Draft cleared by user")

    def _undo(self) -> None:
        """Undo the last text change."""
        success = self._draft_manager.undo()
        if success:
            # Update text edit to match
            current = self._draft_manager.current_text
            self._set_text(current)
            self._update_button_states()

    def _redo(self) -> None:
        """Redo the last undone action."""
        success = self._draft_manager.redo()
        if success:
            # Update text edit to match
            current = self._draft_manager.current_text
            self._set_text(current)
            self._update_button_states()

    def _prepare_whatsapp(self) -> None:
        """Prepare the message for WhatsApp."""
        text = self.text_edit.toPlainText().strip()
        if not text:
            QMessageBox.warning(self, "No Text", "There is no text to prepare.")
            return

        # Emit signal with the approved message
        # The main window will handle opening WhatsApp Web
        text_preview = f"Recipient: TBD\nMessage: {text}\nCharacters: {len(text)}"
        QMessageBox.information(
            self,
            "Message Prepared",
            f"The following message is ready for WhatsApp:\n\n{text}\n\n"
            f"Characters: {len(text)}\n\n"
            f"Please select the recipient in the application."
        )
        logger.info(f"WhatsApp message prepared: {len(text)} characters")

    def _set_undo_state(self, enabled: bool) -> None:
        """Set the undo button state."""
        self._btn_undo.setEnabled(enabled)

    def _set_redo_state(self, enabled: bool) -> None:
        """Set the redo button state."""
        self._btn_redo.setEnabled(enabled)

    def _on_text_changed(self, text: str) -> None:
        """Handle draft text changes from the manager."""
        self._current_text = text
        if not self._updating and self.text_edit.toPlainText() != text:
            self._set_text(text)
        self._update_button_states()

    def _set_text(self, text: str) -> None:
        """Set the editor text without triggering feedback loops."""
        self._updating = True
        try:
            self.text_edit.setPlainText(text)
        finally:
            self._updating = False

    def _clear_display(self) -> None:
        """Reset the editor and transcription labels to the empty state."""
        self._set_text("")
        self._original_transcription = ""
        self._cleaned_transcription = ""
        self._label_original.setText("Original Transcription")
        self._label_cleaned.setText("Cleaned Transcription")
        self._label_info.setText("No transcription yet. Press Ctrl+Shift+V to record.")
        self._info_bar.setText("")
        self._btn_copy.setEnabled(False)
        self._btn_clear.setEnabled(False)
        self._btn_prepare.setEnabled(False)
        self._update_button_states()

    def _update_display(self, original: str, cleaned: str, info: str = "") -> None:
        """Update the transcription display labels.

        Args:
            original: Original transcription text.
            cleaned: Cleaned/normalized transcription text.
            info: Information message shown in the info bar.
        """
        self._original_transcription = original
        self._cleaned_transcription = cleaned

        # Update labels
        self._label_original.setText(f"Original: \"{original[:60] if original else ''}...\"")
        self._label_cleaned.setText(f"Cleaned: \"{cleaned[:60] if cleaned else ''}...\"")

        # Update info bar
        if info:
            self._info_bar.setText(info)
        else:
            self._info_bar.setText("")

        # Update info label if no transcription
        if not original and not cleaned:
            self._label_info.setText("No transcription yet. Press Ctrl+Shift+V to record.")
        else:
            self._label_info.setText("")

        # Enable buttons based on content
        has_text = bool(original.strip() or cleaned.strip())
        self._btn_copy.setEnabled(has_text)
        self._btn_clear.setEnabled(has_text)
        self._btn_prepare.setEnabled(has_text)

    def _update_button_states(self) -> None:
        """Update the enabled state of all action buttons."""
        current = self.text_edit.toPlainText()
        has_text = bool(current.strip())
        # Check undo/redo capability
        can_undo = (self._draft_manager._undo_stack is not None 
                    and len(self._draft_manager._undo_stack) > 0)
        can_redo = (self._draft_manager._redo_stack is not None 
                    and len(self._draft_manager._redo_stack) > 0)
        self._btn_clear.setEnabled(has_text)
        self._btn_undo.setEnabled(can_undo)
        self._btn_redo.setEnabled(can_redo)

    def set_transcription(self, original: str, cleaned: str) -> None:
        """Set the original and cleaned transcriptions.

        Args:
            original: The raw Whisper transcription.
            cleaned: The normalized/cleaned transcription.
        """
        self._original_transcription = original
        self._cleaned_transcription = cleaned
        self._update_display(original, cleaned, "Transcription ready — review and edit")

        # Set the draft manager text (prefer the cleaned text for editing)
        draft_text = cleaned if cleaned.strip() else original
        self._draft_manager.current_text = draft_text

        # Enable action buttons
        self._btn_copy.setEnabled(True)
        self._btn_clear.setEnabled(True)
        self._btn_prepare.setEnabled(True)

    def can_undo(self) -> bool:
        """Check if undo is available."""
        return self._draft_manager._undo_stack is not None and len(self._draft_manager._undo_stack) > 0

    def can_redo(self) -> bool:
        """Check if redo is available."""
        return self._draft_manager._redo_stack is not None and len(self._draft_manager._redo_stack) > 0

    def get_transcription_text(self) -> str:
        """Get the current transcription text from the editor.

        Returns:
            The current text in the editor.
        """
        return self.text_edit.toPlainText()