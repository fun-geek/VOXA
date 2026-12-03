"""VOXA Application Settings.

Manages persistent application configuration including shortcut settings,
speech recognition parameters, and user preferences.
"""

from __future__ import annotations

import json
import os
from pathlib import Path


# Default settings values
DEFAULT_SHORTCUT = "ctrl+shift+v"
DEFAULT_MODEL = "small"
DEFAULT_DEVICE = "cpu"
DEFAULT_COMPUTE_TYPE = "int8"
DEFAULT_LANGUAGE = "en"
DEFAULT_STARTUP_MINIMIZED = False
DEFAULT_TEMP_DIR = "temp"
DEFAULT_AUDIO_FORMAT = "wav"
DEFAULT_AUDIO_SAMPLE_RATE = 16000
DEFAULT_AUDIO_CHANNELS = 1
DEFAULT_FAST_MODE = True
DEFAULT_BEAM_SIZE = 1


def get_config_path() -> Path:
    """Get the path to the application configuration file.

    Returns:
        Path to the JSON configuration file.
    """
    # Config file located in user's app data directory
    app_data = os.getenv("APPDATA", Path.home())
    config_dir = Path(app_data) / "VOXA"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir / "settings.json"


def load_settings() -> dict:
    """Load settings from the configuration file.

    Returns:
        Dictionary containing the loaded settings. Falls back to defaults
        if the configuration file does not exist or is invalid.
    """
    config_path = get_config_path()
    try:
        if config_path.exists():
            with open(config_path, "r", encoding="utf-8") as f:
                settings = json.load(f)
            # Ensure all default keys exist
            for key, value in _get_defaults().items():
                settings.setdefault(key, value)
            return settings
    except (json.JSONDecodeError, IOError, OSError):
        # If config file is corrupted, fall back to defaults
        pass
    return _get_defaults()


def save_settings(settings: dict) -> None:
    """Save settings to the configuration file.

    Args:
        settings: Dictionary containing the settings to save.
    """
    config_path = get_config_path()
    try:
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2)
    except (IOError, OSError) as e:
        # Log error but don't raise - settings are not critical
        print(f"Warning: Failed to save settings: {e}")


def _get_defaults() -> dict:
    """Get default settings dictionary.

    Returns:
        Dictionary with all default setting values.
    """
    return {
        "shortcut": DEFAULT_SHORTCUT,
        "model": DEFAULT_MODEL,
        "device": DEFAULT_DEVICE,
        "compute_type": DEFAULT_COMPUTE_TYPE,
        "language": DEFAULT_LANGUAGE,
        "startup_minimized": DEFAULT_STARTUP_MINIMIZED,
        "temp_dir": DEFAULT_TEMP_DIR,
        "audio_format": DEFAULT_AUDIO_FORMAT,
        "audio_sample_rate": DEFAULT_AUDIO_SAMPLE_RATE,
        "audio_channels": DEFAULT_AUDIO_CHANNELS,
        "fast_mode": DEFAULT_FAST_MODE,
        "beam_size": DEFAULT_BEAM_SIZE,
    }


def get_shortcut(self) -> str:
    """Get the current global keyboard shortcut configuration.

    Returns:
        String representing the shortcut (e.g., "ctrl+shift+v").
    """
    settings = load_settings()
    return settings.get("shortcut", DEFAULT_SHORTCUT)


def get_model_config() -> dict:
    """Get the speech recognition model configuration.

    Returns:
        Dictionary with model, device, compute_type, and language settings.
    """
    settings = load_settings()
    return {
        "model": settings.get("model", DEFAULT_MODEL),
        "device": settings.get("device", DEFAULT_DEVICE),
        "compute_type": settings.get("compute_type", DEFAULT_COMPUTE_TYPE),
        "language": settings.get("language", DEFAULT_LANGUAGE),
    }


def update_shortcut(shortcut: str) -> None:
    """Update the global keyboard shortcut.

    Args:
        shortcut: String representing the new shortcut (e.g., "ctrl+shift+v").
    """
    settings = load_settings()
    settings["shortcut"] = shortcut
    save_settings(settings)


def update_model_config(model: str | None = None,
                        device: str | None = None,
                        compute_type: str | None = None,
                        language: str | None = None) -> None:
    """Update the speech recognition model configuration.

    Args:
        model: Model name (e.g., "small", "base", "medium", "large").
        device: Computation device ("cpu" or "cuda").
        compute_type: Compute type ("int8", "float16", etc.).
        language: Language code (e.g., "en", "es", "fr").
    """
    settings = load_settings()
    if model is not None:
        settings["model"] = model
    if device is not None:
        settings["device"] = device
    if compute_type is not None:
        settings["compute_type"] = compute_type
    if language is not None:
        settings["language"] = language
    save_settings(settings)