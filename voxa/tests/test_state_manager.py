"""Tests for VOXA State Manager.

Validates the state machine transitions and state management
functionality per the Phase 1 requirements.
"""

from __future__ import annotations

import pytest

from voxa.core.state_manager import VoxaState, StateManager


class TestVoxaState:
    """Tests for the VoxaState enumeration."""

    def test_all_states_exist(self) -> None:
        """Verify all expected states are defined."""
        expected_states = [
            "IDLE",
            "RECORDING",
            "PROCESSING",
            "DRAFT_READY",
            "EDITING",
            "RECIPIENT_SELECTED",
            "PREVIEW",
            "APPROVED",
            "WHATSAPP_READY",
            "SENT",
            "ERROR",
            "CANCELLED",
        ]

        for state_name in expected_states:
            assert hasattr(VoxaState, state_name), f"Missing state: {state_name}"
            assert getattr(VoxaState, state_name).name == state_name

    def test_states_are_enum(self) -> None:
        """Verify VoxaState is a proper Enum (int-comparable)."""
        # VoxaState values are int-based, so comparison with int should work
        assert VoxaState.IDLE.value == 1
        assert VoxaState.RECORDING.value == 2
        # Check it's an enum instance
        from enum import Enum
        assert isinstance(VoxaState.IDLE, Enum)


class TestStateManagerInitialization:
    """Tests for StateManager initialization and basic properties."""

    def test_initial_state_idle(self) -> None:
        """Application starts in IDLE state by default."""
        manager = StateManager()
        assert manager.current_state == VoxaState.IDLE

    def test_initial_state_custom(self) -> None:
        """Application can start in a custom state."""
        manager = StateManager(VoxaState.RECORDING)
        assert manager.current_state == VoxaState.RECORDING

    def test_add_observer(self) -> None:
        """Observer functions can be registered."""
        manager = StateManager()
        called = []

        def observer(old_state, new_state):
            called.append((old_state, new_state))

        manager.add_observer(observer)
        manager.transition_to(VoxaState.RECORDING)
        assert len(called) == 1
        assert called[0] == (VoxaState.IDLE, VoxaState.RECORDING)

    def test_remove_observer(self) -> None:
        """Observer functions can be unregistered."""
        manager = StateManager()
        called = []

        def observer(old_state, new_state):
            called.append((old_state, new_state))

        manager.add_observer(observer)
        manager.remove_observer(observer)
        manager.transition_to(VoxaState.PROCESSING)
        assert len(called) == 0


# --- Tests for allowed transitions ---

class TestTransitionsFromIdle:
    """Tests for state transitions starting from IDLE state."""

    @pytest.fixture(autouse=True)
    def manager(self) -> StateManager:
        """Provide a fresh manager for each test."""
        return StateManager()

    def test_idle_to_recording(self, manager: StateManager) -> None:
        """IDLE -> RECORDING is allowed."""
        assert manager.transition_to(VoxaState.RECORDING) is True

    def test_idle_cannot_go_directly(self, manager: StateManager) -> None:
        """IDLE -> DRAFT_READY should be rejected."""
        assert manager.transition_to(VoxaState.DRAFT_READY) is False


class TestTransitionsFromRecording:
    """Tests for transitions starting from RECORDING state."""

    @pytest.fixture(autouse=True)
    def manager(self) -> StateManager:
        m = StateManager()
        m.transition_to(VoxaState.RECORDING)
        return m

    def test_recording_to_processing(self, manager: StateManager) -> None:
        """RECORDING -> PROCESSING is allowed."""
        assert manager.transition_to(VoxaState.PROCESSING) is True

    def test_recording_cannot_go_to_draft_ready(self, manager: StateManager) -> None:
        """RECORDING -> DRAFT_READY should be rejected."""
        assert manager.transition_to(VoxaState.DRAFT_READY) is False


class TestTransitionsFromProcessing:
    """Tests for transitions starting from PROCESSING state."""

    @pytest.fixture(autouse=True)
    def manager(self) -> StateManager:
        m = StateManager()
        m.transition_to(VoxaState.RECORDING)
        m.transition_to(VoxaState.PROCESSING)
        return m

    def test_processing_to_draft_ready(self, manager: StateManager) -> None:
        """PROCESSING -> DRAFT_READY is allowed."""
        assert manager.transition_to(VoxaState.DRAFT_READY) is True

    def test_processing_cannot_go_to_recording(self, manager: StateManager) -> None:
        """PROCESSING -> RECORDING should be rejected."""
        assert manager.transition_to(VoxaState.RECORDING) is False


class TestTransitionsFromDraftReady:
    """Tests for transitions starting from DRAFT_READY state."""

    @pytest.fixture(autouse=True)
    def manager(self) -> StateManager:
        m = StateManager()
        m.transition_to(VoxaState.RECORDING)
        m.transition_to(VoxaState.PROCESSING)
        m.transition_to(VoxaState.DRAFT_READY)
        return m

    def test_draft_ready_to_editing(self, manager: StateManager) -> None:
        """DRAFT_READY -> EDITING is allowed."""
        assert manager.transition_to(VoxaState.EDITING) is True

    def test_editing_to_draft_ready(self, manager: StateManager) -> None:
        """EDITING -> DRAFT_READY is allowed."""
        manager.transition_to(VoxaState.EDITING)
        assert manager.transition_to(VoxaState.DRAFT_READY) is True

    def test_draft_ready_to_recipient_selected(self, manager: StateManager) -> None:
        """DRAFT_READY -> RECIPIENT_SELECTED is allowed."""
        assert manager.transition_to(VoxaState.RECIPIENT_SELECTED) is True

    def test_draft_ready_to_invalid_sent(self, manager: StateManager) -> None:
        """DRAFT_READY -> SENT should be rejected."""
        assert manager.transition_to(VoxaState.SENT) is False


class TestTransitionsFromRecipientSelected:
    """Tests for transitions starting from RECIPIENT_SELECTED state."""

    @pytest.fixture(autouse=True)
    def manager(self) -> StateManager:
        m = StateManager()
        m.transition_to(VoxaState.RECORDING)
        m.transition_to(VoxaState.PROCESSING)
        m.transition_to(VoxaState.DRAFT_READY)
        m.transition_to(VoxaState.RECIPIENT_SELECTED)
        return m

    def test_recipient_selected_to_preview(self, manager: StateManager) -> None:
        """RECIPIENT_SELECTED -> PREVIEW is allowed."""
        assert manager.transition_to(VoxaState.PREVIEW) is True

    def test_recipient_selected_to_invalid_approved(self, manager: StateManager) -> None:
        """RECIPIENT_SELECTED -> APPROVED should be rejected."""
        assert manager.transition_to(VoxaState.APPROVED) is False


class TestTransitionsFromPreview:
    """Tests for transitions starting from PREVIEW state."""

    @pytest.fixture(autouse=True)
    def manager(self) -> StateManager:
        m = StateManager()
        m.transition_to(VoxaState.RECORDING)
        m.transition_to(VoxaState.PROCESSING)
        m.transition_to(VoxaState.DRAFT_READY)
        m.transition_to(VoxaState.RECIPIENT_SELECTED)
        m.transition_to(VoxaState.PREVIEW)
        return m

    def test_preview_to_approved(self, manager: StateManager) -> None:
        """PREVIEW -> APPROVED is allowed."""
        assert manager.transition_to(VoxaState.APPROVED) is True

    def test_preview_to_draft_ready(self, manager: StateManager) -> None:
        """PREVIEW -> DRAFT_READY is allowed (user rejects)."""
        assert manager.transition_to(VoxaState.DRAFT_READY) is True

    def test_preview_cannot_go_to_recipient(self, manager: StateManager) -> None:
        """PREVIEW -> RECIPIENT_SELECTED should be rejected."""
        assert manager.transition_to(VoxaState.RECIPIENT_SELECTED) is False


class TestTransitionsFromApproved:
    """Tests for transitions starting from APPROVED state."""

    @pytest.fixture(autouse=True)
    def manager(self) -> StateManager:
        m = StateManager()
        m.transition_to(VoxaState.RECORDING)
        m.transition_to(VoxaState.PROCESSING)
        m.transition_to(VoxaState.DRAFT_READY)
        m.transition_to(VoxaState.RECIPIENT_SELECTED)
        m.transition_to(VoxaState.PREVIEW)
        m.transition_to(VoxaState.APPROVED)
        return m

    def test_approved_to_whatsapp_ready(self, manager: StateManager) -> None:
        """APPROVED -> WHATSAPP_READY is allowed."""
        assert manager.transition_to(VoxaState.WHATSAPP_READY) is True

    def test_approved_cannot_go_to_preview(self, manager: StateManager) -> None:
        """APPROVED -> PREVIEW should be rejected."""
        assert manager.transition_to(VoxaState.PREVIEW) is False

    def test_approved_cannot_go_to_sent(self, manager: StateManager) -> None:
        """APPROVED -> SENT should be rejected."""
        assert manager.transition_to(VoxaState.SENT) is False


class TestTransitionsFromWhatsAppReady:
    """Tests for transitions starting from WHATSAPP_READY state."""

    @pytest.fixture(autouse=True)
    def manager(self) -> StateManager:
        m = StateManager()
        m.transition_to(VoxaState.RECORDING)
        m.transition_to(VoxaState.PROCESSING)
        m.transition_to(VoxaState.DRAFT_READY)
        m.transition_to(VoxaState.RECIPIENT_SELECTED)
        m.transition_to(VoxaState.PREVIEW)
        m.transition_to(VoxaState.APPROVED)
        m.transition_to(VoxaState.WHATSAPP_READY)
        return m

    def test_whatsapp_ready_to_sent(self, manager: StateManager) -> None:
        """WHATSAPP_READY -> SENT is allowed."""
        assert manager.transition_to(VoxaState.SENT) is True

    def test_whatsapp_ready_to_draft_ready(self, manager: StateManager) -> None:
        """WHATSAPP_READY -> DRAFT_READY is allowed (user cancels)."""
        assert manager.transition_to(VoxaState.DRAFT_READY) is True

    def test_whatsapp_ready_cannot_go_to_approved(self, manager: StateManager) -> None:
        """WHATSAPP_READY -> APPROVED should be rejected."""
        assert manager.transition_to(VoxaState.APPROVED) is False


# --- Tests for ERROR and CANCELLED states using set_state ---

class TestErrorState:
    """Tests for ERROR state transitions."""

    def test_error_to_idle(self) -> None:
        """ERROR -> IDLE is allowed."""
        manager = StateManager()
        manager.set_state(VoxaState.ERROR)
        assert manager.transition_to(VoxaState.IDLE) is True
        assert manager.current_state == VoxaState.IDLE

    def test_error_cannot_go_to_recording(self) -> None:
        """ERROR -> RECORDING should be rejected."""
        manager = StateManager()
        manager.set_state(VoxaState.ERROR)
        assert manager.transition_to(VoxaState.RECORDING) is False

    def test_error_cannot_go_to_draft_ready(self) -> None:
        """ERROR -> DRAFT_READY should be rejected."""
        manager = StateManager()
        manager.set_state(VoxaState.ERROR)
        assert manager.transition_to(VoxaState.DRAFT_READY) is False


class TestCancelledState:
    """Tests for CANCELLED state transitions."""

    def test_cancelled_to_idle(self) -> None:
        """CANCELLED -> IDLE is allowed."""
        manager = StateManager()
        manager.set_state(VoxaState.CANCELLED)
        assert manager.transition_to(VoxaState.IDLE) is True
        assert manager.current_state == VoxaState.IDLE

    def test_cancelled_cannot_go_to_recording(self) -> None:
        """CANCELLED -> RECORDING should be rejected."""
        manager = StateManager()
        manager.set_state(VoxaState.CANCELLED)
        assert manager.transition_to(VoxaState.RECORDING) is False

    def test_cancelled_cannot_go_to_draft_ready(self) -> None:
        """CANCELLED -> DRAFT_READY should be rejected."""
        manager = StateManager()
        manager.set_state(VoxaState.CANCELLED)
        assert manager.transition_to(VoxaState.DRAFT_READY) is False


class TestStateValidation:
    """Tests for state validation helper methods."""

    def test_can_record_from_idle(self) -> None:
        """Recording can only start from IDLE state."""
        manager = StateManager()
        assert manager.can_record() is True

    def test_cannot_record_from_recording(self) -> None:
        """Cannot start recording while already recording."""
        manager = StateManager()
        manager.transition_to(VoxaState.RECORDING)
        assert manager.can_record() is False

    def test_can_process_from_recording(self) -> None:
        """Processing can start from RECORDING state."""
        manager = StateManager()
        manager.transition_to(VoxaState.RECORDING)
        assert manager.can_process() is True

    def test_cannot_process_from_idle(self) -> None:
        """Cannot process from IDLE state."""
        manager = StateManager()
        assert manager.can_process() is False

    def test_error_resets_to_idle(self) -> None:
        """ERROR state always resets to IDLE."""
        manager = StateManager()
        manager.set_state(VoxaState.ERROR)
        assert manager.transition_to(VoxaState.IDLE) is True
        assert manager.current_state == VoxaState.IDLE

    def test_can_approve_from_approved(self) -> None:
        """Approval can only happen from APPROVED state."""
        manager = StateManager()
        # Need to go through the full workflow to reach APPROVED
        manager.transition_to(VoxaState.RECORDING)
        manager.transition_to(VoxaState.PROCESSING)
        manager.transition_to(VoxaState.DRAFT_READY)
        manager.transition_to(VoxaState.RECIPIENT_SELECTED)
        manager.transition_to(VoxaState.PREVIEW)
        manager.transition_to(VoxaState.APPROVED)
        assert manager.can_approve() is True

    def test_cannot_approve_from_other_states(self) -> None:
        """Approval cannot happen from non-APPROVED states."""
        manager = StateManager()
        assert manager.can_approve() is False

    def test_cannot_direct_draft_to_sent(self) -> None:
        """Direct DRAFT_READY -> SENT must be forbidden."""
        manager = StateManager()
        manager.transition_to(VoxaState.DRAFT_READY)
        assert manager.transition_to(VoxaState.SENT) is False