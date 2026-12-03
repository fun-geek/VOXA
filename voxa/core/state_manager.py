"""VOXA Central State Manager.

Manages the application state machine and validates state transitions.

The state machine follows the defined workflow:
  IDLE -> RECORDING -> PROCESSING -> DRAFT_READY -> EDITING
           -> DRAFT_READY -> RECIPIENT_SELECTED -> PREVIEW
                -> APPROVED -> WHATSAPP_READY -> SENT
                -> DRAFT_READY

ERROR and CANCELLED transition back to IDLE.

Invalid transitions are rejected and logged.
"""

from __future__ import annotations

from enum import Enum, auto
from typing import Optional


class VoxaState(Enum):
    """Enumeration of all valid VOXA application states."""

    IDLE = auto()
    RECORDING = auto()
    PROCESSING = auto()
    DRAFT_READY = auto()
    EDITING = auto()
    RECIPIENT_SELECTED = auto()
    PREVIEW = auto()
    APPROVED = auto()
    WHATSAPP_READY = auto()
    SENT = auto()
    ERROR = auto()
    CANCELLED = auto()


# Allowed state transitions: (from_state, to_state)
_ALLOWED_TRANSITIONS = {
    (VoxaState.IDLE, VoxaState.RECORDING),
    (VoxaState.RECORDING, VoxaState.PROCESSING),
    (VoxaState.PROCESSING, VoxaState.DRAFT_READY),
    (VoxaState.DRAFT_READY, VoxaState.EDITING),
    (VoxaState.EDITING, VoxaState.DRAFT_READY),
    (VoxaState.DRAFT_READY, VoxaState.RECIPIENT_SELECTED),
    (VoxaState.RECIPIENT_SELECTED, VoxaState.PREVIEW),
    (VoxaState.PREVIEW, VoxaState.APPROVED),
    (VoxaState.PREVIEW, VoxaState.DRAFT_READY),
    (VoxaState.APPROVED, VoxaState.WHATSAPP_READY),
    (VoxaState.WHATSAPP_READY, VoxaState.SENT),
    (VoxaState.WHATSAPP_READY, VoxaState.DRAFT_READY),
    (VoxaState.ERROR, VoxaState.IDLE),
    (VoxaState.CANCELLED, VoxaState.IDLE),

    # --- Recovery / cancel paths -------------------------------------
    # A user must always be able to abort the current step and start over.
    (VoxaState.RECORDING, VoxaState.IDLE),        # cancel recording
    (VoxaState.PROCESSING, VoxaState.IDLE),       # cancel / no speech detected
    (VoxaState.DRAFT_READY, VoxaState.IDLE),      # discard draft
    (VoxaState.EDITING, VoxaState.IDLE),          # discard edits
    (VoxaState.RECIPIENT_SELECTED, VoxaState.DRAFT_READY),
    (VoxaState.SENT, VoxaState.IDLE),             # start a new session
    (VoxaState.WHATSAPP_READY, VoxaState.IDLE),   # start a new session

    # The approval dialog can be cancelled or the hand-off can fail; in
    # both cases the draft must remain editable.
    (VoxaState.PREVIEW, VoxaState.IDLE),
    (VoxaState.APPROVED, VoxaState.DRAFT_READY),
    (VoxaState.APPROVED, VoxaState.IDLE),
    (VoxaState.RECIPIENT_SELECTED, VoxaState.IDLE),

    # Recording again replaces the current draft.
    (VoxaState.DRAFT_READY, VoxaState.RECORDING),
    (VoxaState.EDITING, VoxaState.RECORDING),

    # Failures may occur at any point in the capture pipeline.
    (VoxaState.RECORDING, VoxaState.ERROR),
    (VoxaState.PROCESSING, VoxaState.ERROR),
    (VoxaState.DRAFT_READY, VoxaState.ERROR),
}


class StateManager:
    """Manages VOXA application state transitions.

    Responsibilities:
    - Track current application state.
    - Validate state transitions according to the state machine.
    - Handle transitions to ERROR and CANCELLED states.
    - Provide state change notifications.

    Attributes:
        _current_state: The current application state.
        _observers: List of callables to notify on state changes.
    """

    def __init__(self, initial_state: VoxaState = VoxaState.IDLE) -> None:
        """Initialize the StateManager.

        Args:
            initial_state: The starting state. Defaults to IDLE.
        """
        self._current_state: VoxaState = initial_state
        self._observers: list[callable[[VoxaState, VoxaState], None]] = []

    @property
    def current_state(self) -> VoxaState:
        """Get the current application state.

        Returns:
            The current VoxaState enum value.
        """
        return self._current_state

    def add_observer(self, observer: callable[[VoxaState, VoxaState], None]) -> None:
        """Register an observer function for state changes.

        Args:
            observer: Callable that accepts (old_state, new_state) signature.
        """
        self._observers.append(observer)

    def remove_observer(self, observer: callable[[VoxaState, VoxaState], None]) -> None:
        """Unregister a previously registered observer.

        Args:
            observer: The observer to remove.
        """
        if observer in self._observers:
            self._observers.remove(observer)

    def transition_to(self, new_state: VoxaState) -> bool:
        """Attempt to transition to a new state.

        Validates that the transition from the current state to the
        requested state is allowed according to the state machine.

        Args:
            new_state: The target VoxaState to transition to.

        Returns:
            True if the transition was successful, False otherwise.
        """
        current = self._current_state

        # Check if the transition is allowed
        if (current, new_state) in _ALLOWED_TRANSITIONS:
            # Notify observers before changing state
            for observer in self._observers:
                try:
                    observer(current, new_state)
                except Exception as e:
                    # Never crash the app due to observer failures
                    print(f"Warning: State observer error: {e}")

            # Update the state
            self._current_state = new_state
            return True

        # Transition not allowed - log and reject
        print(
            f"State transition rejected: {current.name} -> {new_state.name}. "
            f"Invalid transition."
        )
        return False

    def set_state(self, new_state: VoxaState) -> None:
        """Set the state directly, bypassing transition validation.

        Use only in error handling scenarios where forced state reset is needed.

        Args:
            new_state: The state to set directly.
        """
        old_state = self._current_state
        self._current_state = new_state
        # Notify observers of the direct change
        for observer in self._observers:
            try:
                observer(old_state, new_state)
            except Exception:
                pass

    def reset_to_idle(self) -> None:
        """Reset the application state to IDLE.

        This is used for error recovery and cleanup after exceptional conditions.
        Always valid - transitions from any state to IDLE are allowed.
        """
        self.transition_to(VoxaState.IDLE)

    def can_record(self) -> bool:
        """Check if recording is possible from the current state.

        Returns:
            True if the current state allows starting a recording (IDLE).
        """
        return self._current_state == VoxaState.IDLE

    def can_process(self) -> bool:
        """Check if processing is possible from the current state.

        Returns:
            True if the current state allows moving to PROCESSING (RECORDING).
        """
        return self._current_state == VoxaState.RECORDING

    def can_approve(self) -> bool:
        """Check if approval is possible from the current state.

        Returns:
            True if the current state allows approval (APPROVED).
        """
        return self._current_state == VoxaState.APPROVED

    def __str__(self) -> str:
        """Return string representation of the current state."""
        return self._current_state.name

    def __eq__(self, other: object) -> bool:
        """Enable comparison with VoxaState enum values."""
        if isinstance(other, VoxaState):
            return self._current_state == other
        if isinstance(other, str):
            try:
                return self._current_state.name == other
            except AttributeError:
                return False
        return NotImplemented