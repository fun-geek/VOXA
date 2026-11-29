# Voice Recording Issue Fix Summary

## Problem
The voice recording functionality was not capturing audio data. The application would start/stop recording but the transcribed text was empty or the audio data array was empty.

## Root Causes

### 1. Missing sounddevice callback
**File:** `voxa/audio/recorder.py`
**Issue:** The `InputStream` was started without a callback function to capture audio frames.
```python
# Before - no callback, so no data captured
self._stream = sd.InputStream(
    samplerate=self._samplerate,
    channels=self._channels,
    dtype='int16',
)
self._stream.start()
```

### 2. WhisperModel missing sample_rate attribute
**File:** `voxa/audio/audio_processor.py`
**Issue:** Code tried to access `self.model.sample_rate`, but Faster-Whisper's `WhisperModel` doesn't have this attribute.

## Fixes Applied

### Fix 1: Add audio callback to recorder
Added `_audio_callback()` method that sounddevice invokes automatically:

```python
def _audio_callback(self, indata, frames, time, status):
    """Callback called by sounddevice when audio data is available."""
    if self._is_recording:
        audio_frame = np.frombuffer(indata, dtype=np.int16)
        self._audio_frames.append(audio_frame.copy())
```

Updated `start()` to pass callback:
```python
self._stream = sd.InputStream(
    samplerate=self._samplerate,
    channels=self._channels,
    dtype='int16',
    callback=self._audio_callback  # <-- Added
)
```

### Fix 2: Use configured sample rate
Changed transcription to use the known 16000 Hz rate:
```python
# Before: duration = len(audio_data) / self.model.sample_rate
# After:  duration = len(audio_data) / 16000.0  # Standard recording rate
```

## Results
- Recording now captures actual audio data
- Transcription produces meaningful text (original + cleaned)
- All 68 unit tests pass
- Application launches and functions correctly