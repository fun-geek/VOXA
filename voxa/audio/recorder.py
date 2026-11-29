"""VOXA Audio Recorder Module.

Handles microphone recording using sounddevice, including starting,
stopping, saving to temporary files, and buffer management.

Responsibilities:
- Start microphone recording when explicitly activated.
- Stop recording on explicit user action.
- Convert captured audio to 16 kHz mono float32 for speech recognition.
- Manage audio buffers and recording duration.
- Handle recording failures and edge cases.
- Provide live input level for the UI meter.

Design notes:
- The microphone is opened at a configuration the *device* supports
  (native channel count / sample rate) and converted to 16 kHz mono
  afterwards.  Requesting 16 kHz mono directly from a multi-channel
  array microphone is a common cause of silent recordings.
- Several candidate configurations are tried before giving up.

Security:
- Recording only begins after explicit user action (shortcut press).
- Temporary audio files are cleaned up after processing.
- No automatic recording at startup.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Iterator, Optional, Tuple

import numpy as np
import sounddevice as sd

from voxa.config.security_config import get_temp_dir

logger = logging.getLogger(__name__)

# Whisper always expects 16 kHz mono input.
TARGET_SAMPLE_RATE = 16000

# Anything quieter than this is treated as silence (float32 full scale).
SILENCE_PEAK_THRESHOLD = 1e-4


class RecorderResult:
    """Result of a recording operation."""

    def __init__(self, success: bool, audio_data: Optional[np.ndarray] = None,
                 sample_rate: Optional[int] = None, duration: Optional[float] = None,
                 error: Optional[str] = None) -> None:
        self.success = success
        self.audio_data = audio_data
        self.sample_rate = sample_rate
        self.duration = duration
        self.error = error
        # Diagnostics (populated on stop)
        self.peak: float = 0.0
        self.rms: float = 0.0
        self.device_name: str = ""

    def __repr__(self) -> str:
        if self.success:
            dur = f"{self.duration:.2f}s" if self.duration is not None else "unknown"
            sr = f"{self.sample_rate}Hz" if self.sample_rate else "unknown"
            return f"RecorderResult(success=True, duration={dur}, sample_rate={sr})"
        return f"RecorderResult(success=False, error='{self.error}')"


def _resample_to_target(data: np.ndarray, source_rate: int,
                        target_rate: int = TARGET_SAMPLE_RATE) -> np.ndarray:
    """Resample mono float32 audio to ``target_rate``.

    Uses ``scipy.signal.resample_poly`` when available and falls back to
    linear interpolation.  Resampling quality matters little for speech
    recognition compared with *capturing* the audio at all.
    """
    if data.size == 0 or source_rate == target_rate:
        return data.astype(np.float32, copy=False)

    try:
        from math import gcd

        from scipy.signal import resample_poly

        divisor = gcd(int(source_rate), int(target_rate))
        up = int(target_rate) // divisor
        down = int(source_rate) // divisor
        return resample_poly(data, up, down).astype(np.float32, copy=False)
    except Exception as exc:  # pragma: no cover - defensive fallback
        logger.debug("resample_poly unavailable (%s); using linear interpolation", exc)
        target_len = int(round(data.size * target_rate / source_rate))
        if target_len <= 0:
            return np.zeros(0, dtype=np.float32)
        x_old = np.linspace(0.0, 1.0, data.size, endpoint=False)
        x_new = np.linspace(0.0, 1.0, target_len, endpoint=False)
        return np.interp(x_new, x_old, data).astype(np.float32)


class AudioRecorder:
    """Manages microphone recording for VOXA.

    Attributes:
        _samplerate: Output sample rate (always 16 kHz for Whisper).
        _channels: Output channel count (always mono).
        _device: sounddevice device index, or None for the system default.
        _is_recording: Whether recording is currently in progress.
        _audio_frames: Accumulated mono frames during recording.
        _level: Most recent input level (RMS, 0.0-1.0).
    """

    DEFAULT_SAMPLERATE = TARGET_SAMPLE_RATE
    DEFAULT_CHANNELS = 1
    # Recording duration limits
    MAX_RECORDING_DURATION = 120  # seconds
    MIN_RECORDING_DURATION = 0.5  # seconds

    def __init__(self, samplerate: int = DEFAULT_SAMPLERATE,
                 channels: int = DEFAULT_CHANNELS,
                 device: Optional[int] = None) -> None:
        self._samplerate = int(samplerate)
        self._channels = int(channels)
        self._device = device
        self._is_recording = False
        self._recording_start: Optional[float] = None
        self._audio_frames: list[np.ndarray] = []
        self._stream: Optional[sd.InputStream] = None
        self._monitor_stream: Optional[sd.InputStream] = None
        self._monitoring = False

        # Actual stream configuration negotiated with the device.
        self._stream_samplerate = int(samplerate)
        self._stream_channels = int(channels)
        self._device_name = ""
        self._last_status = ""

        self._level = 0.0
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Device selection / discovery
    # ------------------------------------------------------------------

    def set_device(self, device: Optional[int]) -> bool:
        """Select the input device used for the next recording.

        Args:
            device: sounddevice device index, or None for the system default.

        Returns:
            True if the device was changed, False if a stream is active.
        """
        if self._is_recording or self._monitoring:
            logger.warning("Cannot change microphone while a stream is active")
            return False
        self._device = device
        return True

    def get_device(self) -> Optional[int]:
        """Return the selected device index (None means system default)."""
        return self._device

    def _device_info(self, device: Optional[int] = ...) -> dict:
        """Return information for a device (defaults to the selected one)."""
        target = self._device if device is ... else device
        try:
            if target is None:
                info = sd.query_devices(kind="input")
                return dict(info) if not isinstance(info, dict) else info
            return dict(sd.query_devices(target))
        except Exception as exc:
            logger.warning("Could not query input device %r: %s", target, exc)
            return {}

    def _candidate_settings(self, info: dict) -> Iterator[Tuple[int, int]]:
        """Yield (samplerate, channels) pairs to try, most native first."""
        max_channels = int(info.get("max_input_channels") or 1)
        device_rate = int(float(info.get("default_samplerate") or 48000))

        channel_options: list[int] = []
        for candidate in (max_channels, min(max_channels, 2), 1):
            if candidate >= 1 and candidate not in channel_options:
                channel_options.append(candidate)

        rate_options: list[int] = []
        for candidate in (device_rate, TARGET_SAMPLE_RATE, 48000, 44100):
            if candidate > 0 and candidate not in rate_options:
                rate_options.append(candidate)

        for channels in channel_options:
            for rate in rate_options:
                yield rate, channels

    def _open_stream(self, callback):
        """Open an input stream using the first working configuration.

        Tries the selected device first, then the system default, then every
        supported (samplerate, channels) combination.

        Returns:
            (stream, error_message). ``stream`` is None on failure.
        """
        devices_to_try = [self._device]
        if self._device is not None:
            # Selected device may be unplugged/busy: fall back to the default.
            devices_to_try.append(None)

        errors: list[str] = []

        for device in devices_to_try:
            info = self._device_info(device)

            for rate, channels in self._candidate_settings(info):
                try:
                    sd.check_input_settings(
                        device=device,
                        samplerate=rate,
                        channels=channels,
                        dtype="float32",
                    )
                except Exception as exc:
                    errors.append(f"{device}: {rate} Hz / {channels} ch: {exc}")
                    continue

                try:
                    stream = sd.InputStream(
                        device=device,
                        samplerate=rate,
                        channels=channels,
                        dtype="float32",
                        callback=callback,
                        blocksize=0,
                    )
                    stream.start()
                except Exception as exc:
                    errors.append(f"{device}: {rate} Hz / {channels} ch: {exc}")
                    continue

                self._stream_samplerate = rate
                self._stream_channels = channels
                self._device_name = str(info.get("name", device or "default"))
                logger.info(
                    "Microphone opened: %s @ %d Hz, %d channel(s)",
                    self._device_name, rate, channels,
                )
                if device != self._device:
                    logger.warning(
                        "Selected microphone was unavailable; using system default"
                    )
                return stream, None

        message = " | ".join(errors[:4]) if errors else "no usable input configuration"
        return None, message

    # ------------------------------------------------------------------
    # Audio callbacks
    # ------------------------------------------------------------------

    def _process_block(self, indata) -> Optional[np.ndarray]:
        """Downmix a block to mono float32 and update the input level.

        Multi-channel array microphones often expose extra channels that are
        silent or carry a different beam.  Averaging all channels would dilute
        the signal, so only channels carrying meaningful energy are mixed.
        """
        data = np.asarray(indata, dtype=np.float32)
        if data.ndim > 1 and data.shape[1] > 1:
            channel_rms = np.sqrt(np.mean(np.square(data), axis=0))
            loudest = float(channel_rms.max()) if channel_rms.size else 0.0
            if loudest > 0.0:
                active = channel_rms >= loudest * 0.1
                mono = data[:, active].mean(axis=1)
            else:
                mono = data.mean(axis=1)
        else:
            mono = data.reshape(-1)

        if mono.size:
            rms = float(np.sqrt(np.mean(np.square(mono))))
            self._level = rms
        return mono

    def _audio_callback(self, indata, frames, time_info, status) -> None:
        """sounddevice callback: accumulate mono audio while recording."""
        if status:
            self._last_status = str(status)
            logger.debug("Audio stream status: %s", status)

        mono = self._process_block(indata)
        if mono is None or not self._is_recording:
            return

        with self._lock:
            self._audio_frames.append(mono.copy())

    def _monitor_callback(self, indata, frames, time_info, status) -> None:
        """sounddevice callback used by the 'Test mic' level meter."""
        if status:
            self._last_status = str(status)
        self._process_block(indata)

    # ------------------------------------------------------------------
    # Recording
    # ------------------------------------------------------------------

    def is_recording(self) -> bool:
        """Return True while recording is in progress."""
        return self._is_recording

    def get_stream(self) -> Optional[sd.InputStream]:
        """Return the active recording stream, if any."""
        return self._stream

    def get_level(self) -> float:
        """Return the most recent input level as RMS in the 0.0-1.0 range."""
        return float(self._level)

    def get_device_name(self) -> str:
        """Return the name of the device currently in use."""
        return self._device_name

    def start(self) -> RecorderResult:
        """Start microphone recording.

        Must be called after explicit user activation (shortcut press).
        """
        if self._is_recording:
            return RecorderResult(success=False, error="Recording already in progress")

        # A monitor stream would hold the device; release it first.
        self.stop_monitor()

        with self._lock:
            self._audio_frames = []
        self._level = 0.0
        self._last_status = ""

        # Set the flag *before* starting so the first blocks are captured.
        self._is_recording = True
        stream, error = self._open_stream(self._audio_callback)

        if stream is None:
            self._is_recording = False
            logger.error("Could not open microphone: %s", error)
            return RecorderResult(success=False, error=error)

        self._stream = stream
        self._recording_start = time.time()
        logger.info(
            "Recording started (%s, %.0f Hz, %d ch -> 16 kHz mono)",
            self._device_name, self._stream_samplerate, self._stream_channels,
        )
        return RecorderResult(success=True, sample_rate=self._samplerate)

    def stop(self) -> RecorderResult:
        """Stop recording and return 16 kHz mono float32 audio."""
        if not self._is_recording:
            return RecorderResult(success=False, error="Recording not in progress")

        self._is_recording = False

        try:
            if self._stream is not None:
                try:
                    self._stream.stop()
                finally:
                    self._stream.close()
                self._stream = None
        except Exception as exc:  # pragma: no cover - device removal mid-recording
            logger.warning("Error closing microphone stream: %s", exc)

        duration = time.time() - self._recording_start if self._recording_start else 0.0
        self._recording_start = None

        with self._lock:
            frames = self._audio_frames
            self._audio_frames = []

        if frames:
            audio = np.concatenate(frames).astype(np.float32, copy=False)
        else:
            audio = np.zeros(0, dtype=np.float32)

        audio = _resample_to_target(audio, self._stream_samplerate, self._samplerate)

        peak = float(np.max(np.abs(audio))) if audio.size else 0.0
        rms = float(np.sqrt(np.mean(np.square(audio)))) if audio.size else 0.0

        # Boost quiet speech so Whisper has a usable signal.  Only scale up
        # when there is something meaningful to scale (avoids amplifying hiss),
        # and cap the gain so steady background noise is not blasted to full
        # scale (which can make Whisper hallucinate).
        if peak > SILENCE_PEAK_THRESHOLD:
            gain = min(0.9 / peak, 40.0)
            audio = (audio * gain).astype(np.float32, copy=False)

        logger.info(
            "Recording stopped: %.2fs, %d samples, peak=%.5f, rms=%.5f%s",
            duration, audio.size, peak, rms,
            f", status={self._last_status}" if self._last_status else "",
        )

        result = RecorderResult(
            success=True,
            audio_data=audio,
            sample_rate=self._samplerate,
            duration=duration,
        )
        result.peak = peak
        result.rms = rms
        result.device_name = self._device_name
        return result

    # ------------------------------------------------------------------
    # Live level monitoring ("Test mic")
    # ------------------------------------------------------------------

    def is_monitoring(self) -> bool:
        """Return True while the level meter stream is open."""
        return self._monitoring

    def start_monitor(self) -> bool:
        """Open the microphone without recording, for level metering."""
        if self._is_recording:
            return False
        self.stop_monitor()

        self._level = 0.0
        self._monitoring = True
        stream, error = self._open_stream(self._monitor_callback)

        if stream is None:
            self._monitoring = False
            logger.warning("Could not open microphone for monitoring: %s", error)
            return False

        self._monitor_stream = stream
        return True

    def stop_monitor(self) -> None:
        """Close the level-metering stream if it is open."""
        self._monitoring = False
        stream = self._monitor_stream
        self._monitor_stream = None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Utilities / compatibility
    # ------------------------------------------------------------------

    def feed_audio(self, data: bytes) -> None:
        """Feed raw int16 audio bytes into the buffer (testing helper)."""
        if self._is_recording:
            frame = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
            with self._lock:
                self._audio_frames.append(frame)

    def get_duration(self) -> Optional[float]:
        """Return the current recording duration in seconds."""
        if self._recording_start is not None:
            return time.time() - self._recording_start
        return None

    def get_stream_status(self) -> dict:
        """Return the current status of the recorder."""
        return {
            "is_recording": self._is_recording,
            "is_monitoring": self._monitoring,
            "samplerate": self._stream_samplerate,
            "channels": self._stream_channels,
            "device": self._device,
            "device_name": self._device_name,
            "duration": self.get_duration(),
            "level": self._level,
        }

    def cleanup(self) -> None:
        """Stop all streams and release resources."""
        self.stop_monitor()
        if self._is_recording:
            self.stop()
        if self._stream is not None:
            try:
                self._stream.close()
            except Exception:
                pass
            self._stream = None


def is_microphone_available() -> bool:
    """Check if any microphone is available (standalone function)."""
    try:
        devices = sd.query_devices()
        return any(int(d.get("max_input_channels", 0)) > 0 for d in devices)
    except Exception:
        return False
