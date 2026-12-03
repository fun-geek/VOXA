"""Tests for the low-latency transcription settings.

These cover model selection, decode options and the fast-mode control without
loading a real Whisper model.
"""

from __future__ import annotations

import numpy as np
import pytest

from PySide6.QtWidgets import QApplication

from voxa.audio import audio_processor
from voxa.audio.audio_processor import WhisperEngine, select_model
from voxa.core.state_manager import VoxaState
from voxa.ui.main_screen import MainScreen


class _FakeInfo:
    language = "en"


class _FakeSegment:
    text = " hello world "


class _FakeModel:
    def __init__(self) -> None:
        self.kwargs: dict | None = None

    def transcribe(self, audio, **kwargs):
        self.kwargs = kwargs
        return iter([_FakeSegment()]), _FakeInfo()


class TestModelSelection:
    """Fast mode must pick a smaller model that matches the language."""

    def test_normal_mode_keeps_the_configured_model(self) -> None:
        assert select_model("small", "en", False) == "small"
        assert select_model("medium", "es", False) == "medium"

    def test_fast_mode_uses_english_model_for_english(self) -> None:
        assert select_model("small", "en", True) == "base.en"
        assert select_model("small", "en-US", True) == "base.en"

    def test_fast_mode_uses_multilingual_model_elsewhere(self) -> None:
        assert select_model("small", "es", True) == "base"
        assert select_model("small", "hi", True) == "base"


class TestDecodeOptions:
    """Greedy decoding and no timestamps keep latency down."""

    def _engine_with_fake_model(self, beam_size: int = 1) -> WhisperEngine:
        engine = WhisperEngine(model_size="base.en", beam_size=beam_size)
        engine.model = _FakeModel()
        engine._loaded = True
        return engine

    def test_greedy_decoding_is_used(self) -> None:
        engine = self._engine_with_fake_model()
        result = engine.transcribe(np.zeros(16000, dtype=np.float32))

        assert result.success is True
        assert result.text == "hello world"
        assert engine.model.kwargs["beam_size"] == 1
        assert engine.model.kwargs["best_of"] == 1
        assert engine.model.kwargs["without_timestamps"] is True
        assert engine.model.kwargs["vad_filter"] is True
        assert engine.model.kwargs["condition_on_previous_text"] is False

    def test_custom_beam_size_is_forwarded(self) -> None:
        engine = self._engine_with_fake_model(beam_size=5)
        engine.transcribe(np.zeros(16000, dtype=np.float32))

        assert engine.model.kwargs["beam_size"] == 5
        assert engine.model.kwargs["best_of"] == 5

    def test_empty_audio_returns_quickly(self) -> None:
        engine = self._engine_with_fake_model()
        result = engine.transcribe(np.zeros(0, dtype=np.float32))
        assert result.success is True
        assert result.text == ""


class TestModelLoad:
    """Concurrent warm-up and transcription must not double-load the model."""

    def test_model_is_loaded_once(self, monkeypatch) -> None:
        calls: list[tuple] = []

        class CountingModel:
            def __init__(self, *args, **kwargs):
                calls.append((args, kwargs))

        monkeypatch.setattr(audio_processor, "WhisperModel", CountingModel)

        engine = WhisperEngine(model_size="base.en")
        assert engine.load_model() is True
        assert engine.load_model() is True
        assert len(calls) == 1


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


class TestFastModeControl:
    """The main screen exposes a persisted fast-mode toggle."""

    def test_setter_does_not_reemit(self, qt_app) -> None:
        screen = MainScreen()
        try:
            received: list[bool] = []
            screen.fast_mode_toggled.connect(received.append)

            screen.set_fast_mode(True)
            assert screen.fast_mode_check.isChecked() is True
            assert received == []

            screen.fast_mode_check.setChecked(False)
            assert received == [False]
        finally:
            screen.deleteLater()

    def test_toggle_is_disabled_while_busy(self, qt_app) -> None:
        screen = MainScreen()
        try:
            screen.set_state(VoxaState.PROCESSING)
            assert screen.fast_mode_check.isEnabled() is False

            screen.set_state(VoxaState.RECORDING)
            assert screen.fast_mode_check.isEnabled() is False

            screen.set_state(VoxaState.IDLE)
            assert screen.fast_mode_check.isEnabled() is True
        finally:
            screen.deleteLater()
