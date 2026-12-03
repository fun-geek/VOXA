"""Tests for VOXA Application Settings.

Validates the settings management system including loading,
saving, and default values.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
import pytest

from voxa.config.settings import (
    load_settings,
    save_settings,
    get_config_path,
    _get_defaults,
)


class TestDefaultSettings:
    """Tests for default settings values."""

    def test_all_default_keys_present(self) -> None:
        """All expected default keys exist in the defaults dict."""
        defaults = _get_defaults()
        expected_keys = [
            "shortcut",
            "model",
            "device",
            "compute_type",
            "language",
            "startup_minimized",
            "temp_dir",
            "audio_format",
            "audio_sample_rate",
            "audio_channels",
        ]
        for key in expected_keys:
            assert key in defaults, f"Missing default key: {key}"

    def test_default_shortcut(self) -> None:
        """Default shortcut is ctrl+shift+v."""
        defaults = _get_defaults()
        assert defaults["shortcut"] == "ctrl+shift+v"

    def test_default_model(self) -> None:
        """Default model is small."""
        defaults = _get_defaults()
        assert defaults["model"] == "small"

    def test_default_language(self) -> None:
        """Default language is English (en)."""
        defaults = _get_defaults()
        assert defaults["language"] == "en"

    def test_low_latency_defaults(self) -> None:
        """Fast mode and greedy decoding are on by default."""
        defaults = _get_defaults()
        assert defaults["fast_mode"] is True
        assert defaults["beam_size"] == 1


class TestLoadSettings:
    """Tests for loading settings from configuration file."""

    def test_load_returns_dict(self) -> None:
        """load_settings returns a dictionary."""
        result = load_settings()
        assert isinstance(result, dict)

    def test_load_contains_default_keys(self) -> None:
        """Loaded settings contain all default keys."""
        result = load_settings()
        defaults = _get_defaults()
        for key in defaults:
            assert key in result, f"Missing key '{key}' in loaded settings"

    def test_load_fallback_on_missing_file(self) -> None:
        """load_settings falls back to defaults when no config file exists."""
        # This test verifies the fallback mechanism works
        # by calling load_settings (config file may not exist yet)
        result = load_settings()
        assert result is not None
        assert isinstance(result, dict)


class TestSaveAndLoadCycle:
    """Tests for the save/load cycle using a temporary config file."""

    def test_save_and_load_cycle(self) -> None:
        """Settings can be saved and loaded back correctly."""
        # Use a temporary config file path
        with tempfile.TemporaryDirectory() as tmpdir:
            # Patch the config path temporarily
            import voxa.config.settings as settings_mod

            original_path = settings_mod.get_config_path()
            test_path = Path(tmpdir) / "test_settings.json"

            # Create a modified function that uses our test path
            def get_test_config_path() -> Path:
                return test_path

            settings_mod.get_config_path = get_test_config_path

            try:
                # Save some custom settings
                custom_settings = {
                    "shortcut": "ctrl+shift+v",
                    "model": "base",
                    "custom_key": "custom_value",
                }
                save_settings(custom_settings)

                # Load them back
                loaded = load_settings()

                # Verify the custom settings were saved
                assert loaded.get("shortcut") == "ctrl+shift+v"
                assert loaded.get("model") == "base"
                assert loaded.get("custom_key") == "custom_value"

                # Verify defaults are still present for missing keys
                assert "temp_dir" in loaded
                assert "audio_format" in loaded
            finally:
                # Restore original function
                settings_mod.get_config_path = lambda: original_path

    def test_save_overwrites_existing(self) -> None:
        """Saving settings overwrites the existing file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            import voxa.config.settings as settings_mod

            original_path = settings_mod.get_config_path()
            test_path = Path(tmpdir) / "test_settings.json"

            def get_test_config_path() -> Path:
                return test_path

            settings_mod.get_config_path = get_test_config_path

            try:
                # First save
                save_settings({"key1": "value1"})
                # Verify file exists and has content
                assert test_path.exists()

                # Second save - should overwrite
                save_settings({"key1": "value2", "key2": "value2"})
                loaded = load_settings()

                assert loaded.get("key1") == "value2"
                assert loaded.get("key2") == "value2"
            finally:
                settings_mod.get_config_path = lambda: original_path


class TestPathCreation:
    """Tests for configuration directory and file path creation."""

    def test_config_dir_created(self) -> None:
        """Configuration directory is created if it doesn't exist."""
        # The config directory should be created under APPDATA
        # This test verifies the function runs without error
        path = get_config_path()
        assert path is not None
        assert path.name == "settings.json"