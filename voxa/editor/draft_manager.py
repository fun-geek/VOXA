"""VOXA Draft Manager Module.

Manages draft creation, editing, version tracking, undo/redo support,
and text operations for the VOXA application.

Responsibilities:
- Create temporary drafts with version tracking.
- Maintain draft versions and track edits.
- Support undo and redo functionality.
- Copy text to clipboard.
- Clear draft content.
- Prevent accidental loss.
- Save drafts only with user consent.
- Track modification history for undo/redo.
"""

from __future__ import annotations

import logging
import copy
from typing import Optional, List, Tuple, Callable

from PySide6.QtGui import QUndoCommand
from PySide6.QtCore import QObject, Signal, QDateTime

from voxa.config.security_config import get_temp_dir

logger = logging.getLogger(__name__)


class DraftCommand(QUndoCommand):
    """Undo/redo command for text changes.

    Each command tracks the text change and can be undone/redone.
    """

    def __init__(self, text_edit, old_text: str, new_text: str, text: str = "") -> None:
        super().__init__()
        self._text_edit = text_edit
        self._old_text = old_text
        self._new_text = new_text
        self._description = text or "Edit text"

    def undo(self) -> None:
        """Revert the text to the old version."""
        if self._text_edit is not None:
            self._text_edit.setPlainText(self._old_text)

    def redo(self) -> None:
        """Apply the new text version."""
        if self._text_edit is not None:
            self._text_edit.setPlainText(self._new_text)


class DraftInfo:
    """Metadata about a draft state."""

    def __init__(self, text: str, timestamp=None, description: str = "") -> None:
        self.text = text
        self.timestamp = timestamp or QDateTime.currentDateTime()
        self.description = description


class DraftManager(QObject):
    """Manages draft creation, editing, undo/redo, and version tracking.

    Attributes:
        current_text: The current draft text content.
        undo_stack: Stack of undo commands.
        redo_stack: Stack of redo commands.
        draft_history: List of DraftInfo objects for version tracking.
        auto_save_enabled: Whether auto-save is enabled.
    """

    # Signals
    text_changed = Signal(str)  # Emitted when text changes
    undo_enabled = Signal(bool)  # Whether undo is available
    redo_enabled = Signal(bool)  # Whether redo is available

    def __init__(self, initial_text: str = "") -> None:
        super().__init__()

        self._current_text: str = initial_text
        self._undo_stack: List[QUndoCommand] = []
        self._redo_stack: List[QUndoCommand] = []
        self._draft_history: List[DraftInfo] = []
        self._max_history: int = 50  # Maximum number of history entries

        self._logger = logging.getLogger(__name__)

    @property
    def current_text(self) -> str:
        """Get the current draft text."""
        return self._current_text

    @current_text.setter
    def current_text(self, text: str) -> None:
        """Set the current draft text with undo support."""
        old_text = self._current_text
        if old_text == text:
            return

        # Create an undo command
        command = DraftCommand(
            None,  # text_edit will be set by the caller
            old_text,
            text,
            text="Edit draft"
        )

        # Clear redo stack when new action is performed
        self._redo_stack.clear()

        # Push undo stack
        self._undo_stack.append(command)

        # Trim history if exceeding max
        if len(self._undo_stack) > self._max_history:
            self._undo_stack = self._undo_stack[-self._max_history:]

        # Update current text
        self._current_text = text

        # Emit signals
        self.text_changed.emit(text)
        self.undo_enabled.emit(len(self._undo_stack) > 0)
        self.redo_enabled.emit(len(self._redo_stack) > 0)

    def undo(self) -> bool:
        """Undo the last action.

        Returns:
            True if undo was successful, False if no actions to undo.
        """
        if not self._undo_stack:
            return False

        command = self._undo_stack.pop()
        command.undo()

        # Move command to redo stack
        self._redo_stack.append(command)

        # Update signals
        self.undo_enabled.emit(len(self._undo_stack) > 0)
        self.redo_enabled.emit(len(self._redo_stack) > 0)

        # Update current text - need to get it from the text edit or maintain it
        # For now, we'll just update the internal state
        new_text = self._undo_stack[-1]._old_text if self._undo_stack else ""
        if self._current_text != new_text:
            self._current_text = new_text
            self.text_changed.emit(new_text)

        return True

    def redo(self) -> bool:
        """Redo the last undone action.

        Returns:
            True if redo was successful, False if no actions to redo.
        """
        if not self._redo_stack:
            return False

        command = self._redo_stack.pop()
        command.redo()

        # Move command back to undo stack
        self._undo_stack.append(command)

        # Update signals
        self.undo_enabled.emit(len(self._undo_stack) > 0)
        self.redo_enabled.emit(len(self._redo_stack) > 0)

        # Update current text
        new_text = command._new_text if hasattr(command, '_new_text') else ""
        if self._current_text != new_text:
            self._current_text = new_text
            self.text_changed.emit(new_text)

        return True

    def clear_history(self) -> None:
        """Clear all undo/redo history."""
        self._undo_stack.clear()
        self._redo_stack.clear()
        self.undo_enabled.emit(False)
        self.redo_enabled.emit(False)

    def get_history(self) -> List[DraftInfo]:
        """Get the draft history list.

        Returns:
            List of DraftInfo objects representing the version history.
        """
        return self._draft_history.copy()


# Convenience functions for standalone use
def create_draft(initial_text: str = "") -> dict:
    """Create a new draft dictionary.

    Args:
        initial_text: Initial text content.

    Returns:
        Dictionary with draft state.
    """
    return {
        "text": initial_text,
        "undo_stack": [],
        "redo_stack": [],
        "history": [DraftInfo(initial_text)],
    }


def update_draft(draft: dict, new_text: str, command: dict | None = None) -> dict:
    """Update a draft with new text.

    Args:
        draft: Current draft dictionary.
        new_text: New text content.
        command: Optional undo command info.

    Returns:
        Updated draft dictionary.
    """
    draft["text"] = new_text
    if command:
        draft.setdefault("undo_stack", []).append(command)
    return draft