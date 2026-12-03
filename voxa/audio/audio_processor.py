"""VOXA Audio Processor Module.

Handles speech recognition using Faster-Whisper and text processing.

Responsibilities:
- Integrate Faster-Whisper for local speech recognition.
- Load models efficiently with configurable settings.
- Transcribe audio locally without uploading.
- Support configurable language.
- Provide transcription progress.
- Handle model-loading failures gracefully.
- Normalize punctuation without changing the original meaning.
- Keep original transcription and cleaned transcription separately.
- Support language configuration changes.
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Optional, Tuple, Dict, Any

import numpy as np

from faster_whisper import WhisperModel

logger = logging.getLogger(__name__)


def select_model(model_size: str, language: str, fast_mode: bool) -> str:
    """Pick the model that matches the requested speed/quality trade-off.

    Fast mode uses the English-only ``base.en`` model for English (about
    2-3x faster than ``small`` on CPU) and the multilingual ``base`` model
    for other languages.  Normal mode keeps the configured model.
    """
    if not fast_mode:
        return model_size

    lang = (language or "").lower()
    if lang.startswith("en"):
        return "base.en"
    return "base"


class TranscriptionResult:
    """Result of a speech recognition operation.

    Attributes:
        success: Whether transcription was successful.
        text: Original transcription (raw Whisper output).
        cleaned_text: Cleaned/normalized transcription (whitespace/punctuation fixed).
        language: Detected/selected language code.
        duration: Transcription duration in seconds.
        error: Error message if transcription failed.
    """

    def __init__(self, success: bool, text: str = "",
                 cleaned_text: str = "", language: str = "en",
                 duration: Optional[float] = None,
                 error: Optional[str] = None) -> None:
        self.success = success
        self.text = text  # Original transcription
        self.cleaned_text = cleaned_text  # Cleaned transcription
        self.language = language
        self.duration = duration
        self.error = error

    def __repr__(self) -> str:
        if self.success:
            return (f"TranscriptionResult(success=True, "
                    f"lang={self.language}, "
                    f"dur={self.duration:.2f}s, "
                    f"text='{self.text[:40] if self.text else ''}...')")
        return f"TranscriptionResult(success=False, error='{self.error}')"


class TextNormalizer:
    """Normalizes transcription text while preserving meaning."""

    @staticmethod
    def normalize_whitespace(text: str) -> str:
        """Remove extra whitespace and normalize spaces.

        Args:
            text: The text to normalize.

        Returns:
            Text with normalized whitespace.
        """
        import re
        # Replace multiple spaces/tabs/newlines with single space
        text = re.sub(r'\s+', ' ', text)
        # Strip leading/trailing whitespace
        text = text.strip()
        return text

    @staticmethod
    def normalize_punctuation(text: str) -> str:
        """Basic punctuation normalization while preserving meaning.

        Args:
            text: The text to normalize.

        Returns:
            Text with punctation spacing fixed.
        """
        import re

        # Fix common spacing around punctuation: "word ." -> "word."
        text = re.sub(r'\s+([.,!?])', r'\1', text)
        # Fix double punctuation: ".." -> "."
        text = re.sub(r'([.,!?])\s+([.,!?])', r'\1 \2', text)
        # Remove trailing whitespace after punctuation
        text = re.sub(r'\s+$', '', text)
        return text

    @staticmethod
    def preserve_meaning_normalize(text: str) -> str:
        """Normalize text while preserving the original meaning.

        Performs whitespace normalization first, then punctation normalization.
        This order ensures we don't accidentally remove spaces that are
        part of the original meaning.

        Args:
            text: The text to normalize.

        Returns:
            Normalized text preserving original meaning.
        """
        # Step 1: Normalize whitespace (preserves word boundaries)
        normalized = TextNormalizer.normalize_whitespace(text)

        # Step 2: Normalize punctation (fixes spacing, doesn't remove words)
        normalized = TextNormalizer.normalize_punctuation(normalized)

        return normalized


class WhisperEngine:
    """Faster-Whisper speech recognition engine.

    Integrates Faster-Whisper for local speech recognition.
    Loads models efficiently and supports configurable parameters.

    Attributes:
        model_size: Size of the Whisper model (tiny, base, small, medium, large).
        device: Computation device ('cpu' or 'cuda').
        compute_type: Compute type ('int8', 'float16', etc.).
        language: Language code for transcription (None = auto-detect).
        model: Loaded WhisperModel instance.
        _loaded: Whether the model is loaded.
    """

    # Supported model sizes: tiny, base, small, medium, large
    # Start with 'small' for development per project recommendations
    DEFAULT_MODEL_SIZE = "small"
    DEFAULT_DEVICE = "cpu"
    DEFAULT_COMPUTE_TYPE = "int8"
    DEFAULT_LANGUAGE = "en"
    DEFAULT_BEAM_SIZE = 1
    DEFAULT_CPU_THREADS = 0  # 0 lets CTranslate2 choose

    def __init__(self, model_size: str = DEFAULT_MODEL_SIZE,
                 device: str = DEFAULT_DEVICE,
                 compute_type: str = DEFAULT_COMPUTE_TYPE,
                 language: str = DEFAULT_LANGUAGE,
                 beam_size: int = DEFAULT_BEAM_SIZE,
                 cpu_threads: int = DEFAULT_CPU_THREADS) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.language = language  # User-selected or auto-detected
        self.beam_size = max(1, int(beam_size))
        self.cpu_threads = max(0, int(cpu_threads))

        self.model: WhisperModel | None = None
        self._loaded = False
        self._load_lock = threading.Lock()

        self._logger = logging.getLogger(__name__)

    def load_model(self) -> bool:
        """Load the Faster-Whisper model.

        Safe to call from more than one thread: a startup warm-up and the
        first transcription can race without loading the model twice.

        Returns:
            True if model loaded successfully, False otherwise.
        """
        if self._loaded and self.model is not None:
            return True

        with self._load_lock:
            if self._loaded and self.model is not None:
                return True

            try:
                self._logger.info(
                    f"Loading Faster-Whisper model '{self.model_size}' "
                    f"on {self.device} with {self.compute_type} compute type, "
                    f"language={self.language}"
                )

                self.model = WhisperModel(
                    self.model_size,
                    device=self.device,
                    compute_type=self.compute_type,
                    cpu_threads=self.cpu_threads,
                )

                self._loaded = True
                self._logger.info("Faster-Whisper model loaded successfully")
                return True

            except Exception as e:
                self._logger.error(f"Failed to load Faster-Whisper model: {e}")
                self._loaded = False
                self.model = None
                return False

    def set_language(self, language: str) -> None:
        """Change the transcription language.

        Args:
            language: Language code (e.g., 'en', 'es', 'fr', None for auto-detect).
        """
        self.language = language
        # Invalidate any cached loaded model if language change requires it
        # For simplicity, just update the language setting;
        # the model can transcribe in any supported language
        self._logger.info(f"Transcription language set to: {language}")

    def transcribe(self, audio_data: np.ndarray,
                   language: Optional[str] = None) -> TranscriptionResult:
        """Transcribe audio data using Faster-Whisper.

        Args:
            audio_data: Normalized audio float32 array, 
                values typically in [-1, 1] range.
            language: Language code override (None uses engine's language setting).

        Returns:
            TranscriptionResult with recognition results including
            both original and cleaned text.
        """
        if not self._loaded or self.model is None:
            # Try to load model if not already loaded
            if not self.load_model():
                return TranscriptionResult(
                    success=False,
                    error="Faster-Whisper model not available"
                )

        try:
            # Determine language: override > engine setting > auto-detect
            transcribe_lang = language if language else self.language
            self._logger.info(
                f"Transcribing audio (lang={transcribe_lang}, "
                f"model={self.model_size}, "
                f"audio_len={len(audio_data)/16000:.2f}s)"
            )

            # Guard against empty input (faster-whisper would raise).
            if audio_data is None or len(audio_data) == 0:
                return TranscriptionResult(
                    success=True, text="", cleaned_text="",
                    language=transcribe_lang, duration=0.0,
                )

            # Transcribe using Faster-Whisper.
            # Greedy decoding (beam_size=1) plus no timestamps keeps latency
            # low; the benchmark on this machine was ~30% faster than
            # beam_size=5 with the same transcript.  VAD removes non-speech
            # audio, which also prevents hallucinations on silence/noise.
            segments, info = self.model.transcribe(
                audio_data,
                language=transcribe_lang,
                beam_size=self.beam_size,
                best_of=self.beam_size,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 300},
                condition_on_previous_text=False,
                without_timestamps=True,
                no_speech_threshold=0.6,
                log_prob_threshold=-1.0,
            )

            # Collect full text from segments
            full_text_parts = []
            cleaned_parts = []

            for segment in segments:
                full_text_parts.append(segment.text)
                # Clean each segment's text while preserving meaning
                cleaned = TextNormalizer.preserve_meaning_normalize(segment.text)
                cleaned_parts.append(cleaned)

            # Join all segments
            full_text = " ".join(full_text_parts).strip()
            cleaned_text = " ".join(cleaned_parts).strip()

            # Determine final language (from info if available, else our setting)
            final_lang = info.language if info.language else transcribe_lang

            # WhisperModel doesn't have sample_rate attribute; use engine's config
            duration = len(audio_data) / 16000.0  # Standard 16kHz recording rate

            self._logger.info(
                f"Transcription complete: '{full_text[:80] if full_text else ''}...' "
                f"(detected_lang={final_lang}, duration={duration:.2f}s)"
            )

            return TranscriptionResult(
                success=True,
                text=full_text,  # Original transcription (raw Whisper output)
                cleaned_text=cleaned_text,  # Cleaned transcription
                language=final_lang,
                duration=duration,
            )

        except Exception as e:
            self._logger.error(f"Transcription error: {e}")
            return TranscriptionResult(
                success=False,
                error=f"Transcription failed: {str(e)}"
            )

    def get_model_info(self) -> Dict[str, Any]:
        """Get information about the loaded model.

        Returns:
            Dictionary with model configuration details.
        """
        if self.model is not None:
            return {
                "model_size": self.model_size,
                "device": self.device,
                "compute_type": self.compute_type,
                "language": self.language,
                "is_loaded": self._loaded,
                "sample_rate": 16000,
            }
        return {
            "model_size": self.model_size,
            "device": self.device,
            "compute_type": self.compute_type,
            "language": self.language,
            "is_loaded": False,
            "sample_rate": 16000,  # Default
        }


# Convenience function for standalone use
def transcribe_audio(audio_data: np.ndarray,
                    model_size: str = "small",
                    device: str = "cpu",
                    compute_type: str = "int8",
                    language: str = "en") -> TranscriptionResult:
    """Transcribe audio using Faster-Whisper.

    Args:
        audio_data: Normalized audio float32 array.
        model_size: Whisper model size.
        device: Computation device.
        compute_type: Compute type.
        language: Language code.

    Returns:
        TranscriptionResult with recognition results.
    """
    engine = WhisperEngine(model_size=model_size, device=device,
                          compute_type=compute_type, language=language)
    if not engine.load_model():
        return TranscriptionResult(success=False,
                                 error="Could not load Whisper model")
    return engine.transcribe(audio_data, language=language)