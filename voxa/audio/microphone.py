"""VOXA Audio Microphone Module.

Detects available microphones and provides microphone information
for the VOXA application.

Responsibilities:
- Detect available recording devices (microphones).
- Provide microphone details (name, input channels, sample rate).
- Handle microphone permission checks.
- Provide default microphone selection.
"""

from __future__ import annotations

import logging
from typing import Optional, List, Dict

import sounddevice as sd


logger = logging.getLogger(__name__)


class MicrophoneInfo:
    """Information about a available microphone."""

    def __init__(self, index: int, name: str, max_input_channels: int,
                 default_samplerate: float = 16000.0) -> None:
        self.index = index
        self.name = name
        self.max_input_channels = max_input_channels
        self.default_samplerate = default_samplerate

    def __repr__(self) -> str:
        return f"MicrophoneInfo(index={self.index}, name='{self.name}', channels={self.max_input_channels})"


def get_microphone_count() -> int:
    """Get the number of available audio input devices.

    Returns:
        Number of microphones detected.
    """
    try:
        return len(get_microphones())
    except Exception as e:
        logger.warning(f"Could not query microphone count: {e}")
        return 0


def get_microphones() -> List[MicrophoneInfo]:
    """Get list of available microphones.

    Returns:
        List of MicrophoneInfo objects representing available input devices.
    """
    microphones = []
    try:
        devices = sd.query_devices()
        for device in devices:
            # Only include devices with input channels
            if device.get('max_input_channels', 0) > 0:
                info = MicrophoneInfo(
                    index=device.get('index', 0),
                    name=device.get('name', 'Unknown'),
                    max_input_channels=device.get('max_input_channels', 1),
                    default_samplerate=device.get('default_samplerate', 16000.0),
                )
                microphones.append(info)
    except Exception as e:
        logger.error(f"Error querying microphones: {e}")
    return microphones


def get_default_microphone() -> Optional[MicrophoneInfo]:
    """Get the default microphone device.

    Returns:
        MicrophoneInfo for the default input device, or None if unavailable.
    """
    try:
        devices = sd.query_devices()
        # Find the default input device
        default_idx = sd.default.device[0] if sd.default.device else None
        if default_idx is not None and default_idx >= 0:
            for d in devices:
                if d.get('index') == default_idx and d.get('max_input_channels', 0) > 0:
                    return MicrophoneInfo(
                        index=d.get('index', default_idx),
                        name=d.get('name', 'Unknown'),
                        max_input_channels=d.get('max_input_channels', 1),
                        default_samplerate=d.get('default_samplerate', 16000.0),
                    )
    except Exception as e:
        logger.warning(f"Could not get default microphone: {e}")
    return None


def is_microphone_available() -> bool:
    """Check if any microphone is available.

    Returns:
        True if at least one microphone is available, False otherwise.
    """
    return get_microphone_count() > 0


# Convenience function for backward compatibility
def list_microphones() -> List[MicrophoneInfo]:
    """Alias for get_microphones().

    Returns:
        List of MicrophoneInfo objects.
    """
    return get_microphones()