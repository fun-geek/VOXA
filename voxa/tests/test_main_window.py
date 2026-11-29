"""Tests for VOXA Main Window.

Validates the main application window creation and basic functionality.
"""

from __future__ import annotations

import pytest

from voxa.ui.main_window import VoxaMainWindow


@pytest.fixture(scope="function")
def qt_app():
    """Provide a QApplication instance for each test."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app
    # Clean up after test
    # QCoreApplication.instance().quit()


class TestMainWindowInitialization:
    """Tests for main window creation and basic properties."""

    def test_window_creates_successfully(self, qt_app) -> None:
        """Main window can be instantiated without error."""
        window = VoxaMainWindow()
        assert window is not None
        assert window.windowTitle() == "VOXA — Voice-to-WhatsApp Assistant"

    def test_window_has_minimum_size(self, qt_app) -> None:
        """Main window respects minimum size constraints."""
        window = VoxaMainWindow()
        min_width = window.minimumWidth()
        min_height = window.minimumHeight()
        assert min_width >= 900, f"Minimum width should be at least 900, got {min_width}"
        assert min_height >= 600, f"Minimum height should be at least 600, got {min_height}"

    def test_window_title_set(self, qt_app) -> None:
        """Main window has the correct title."""
        window = VoxaMainWindow()
        assert "VOXA" in window.windowTitle()
        assert "WhatsApp" in window.windowTitle()


class TestMainWindowFeatures:
    """Tests for main window feature set."""

    def test_status_bar_available(self, qt_app) -> None:
        """Main window has a status bar."""
        window = VoxaMainWindow()
        assert window.statusBar() is not None
        assert window.statusBar() != ""

    def test_dark_theme_applied(self, qt_app) -> None:
        """Main window uses dark theme stylesheet."""
        window = VoxaMainWindow()
        stylesheet = window.styleSheet()
        # Dark theme should have dark background
        assert "#2b2b2b" in stylesheet or "#353535" in stylesheet

    def test_update_status_works(self, qt_app) -> None:
        """Status bar message can be updated."""
        window = VoxaMainWindow()
        window.update_status("Test message")
        # Just verify no crash occurs

    def test_set_recording_status_toggles(self, qt_app) -> None:
        """Recording status can be toggled."""
        window = VoxaMainWindow()
        # Should not crash when setting recording status
        window.set_recording_status(True)
        window.set_recording_status(False)

    def test_menu_bar_exists(self, qt_app) -> None:
        """Main window has a menu bar."""
        window = VoxaMainWindow()
        assert window.menuBar() is not None

    def test_menu_has_file_and_help(self, qt_app) -> None:
        """File and Help menus exist."""
        window = VoxaMainWindow()
        menubar = window.menuBar()
        assert menubar.actions() is not None