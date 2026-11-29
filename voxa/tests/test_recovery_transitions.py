"""Tests for recovery / re-record state transitions.

Recording a second message, cancelling, and recovering from errors must all
be possible without restarting the application.
"""

from __future__ import annotations

from voxa.core.state_manager import StateManager, VoxaState


def _manager_at(state: VoxaState) -> StateManager:
    manager = StateManager(VoxaState.IDLE)
    if state == VoxaState.IDLE:
        return manager
    manager.transition_to(VoxaState.RECORDING)
    if state == VoxaState.RECORDING:
        return manager
    manager.transition_to(VoxaState.PROCESSING)
    if state == VoxaState.PROCESSING:
        return manager
    manager.transition_to(VoxaState.DRAFT_READY)
    if state == VoxaState.DRAFT_READY:
        return manager
    manager.transition_to(VoxaState.EDITING)
    return manager


class TestRecoveryTransitions:
    def test_recording_can_be_cancelled(self) -> None:
        assert _manager_at(VoxaState.RECORDING).transition_to(VoxaState.IDLE) is True

    def test_processing_can_be_cancelled(self) -> None:
        assert _manager_at(VoxaState.PROCESSING).transition_to(VoxaState.IDLE) is True

    def test_draft_ready_can_be_discarded(self) -> None:
        assert _manager_at(VoxaState.DRAFT_READY).transition_to(VoxaState.IDLE) is True

    def test_draft_ready_can_record_again(self) -> None:
        assert (
            _manager_at(VoxaState.DRAFT_READY).transition_to(VoxaState.RECORDING)
            is True
        )

    def test_editing_can_record_again(self) -> None:
        assert (
            _manager_at(VoxaState.EDITING).transition_to(VoxaState.RECORDING) is True
        )

    def test_recording_failure_can_enter_error(self) -> None:
        assert _manager_at(VoxaState.RECORDING).transition_to(VoxaState.ERROR) is True

    def test_processing_failure_can_enter_error(self) -> None:
        assert _manager_at(VoxaState.PROCESSING).transition_to(VoxaState.ERROR) is True
