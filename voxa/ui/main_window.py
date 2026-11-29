"""VOXA Main Window.

The primary application window for VOXA — Voice-to-WhatsApp Assistant.

Provides the main GUI interface built with PySide6 using a clean dark theme.

Features:
- Dark theme interface.
- System tray integration capability.
- Centralized state management.
- Menu bar with File, View, and Help options.
- Status bar for application status.
"""

from __future__ import annotations

import sys
from typing import Optional

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QStatusBar,
    QMenu,
    QMenuBar,
    QMessageBox,
)
from PySide6.QtGui import QIcon, QAction
from PySide6.QtCore import QCoreApplication


class VoxaMainWindow(QMainWindow):
    """Main application window for VOXA.

    The main window serves as the container for the application's
    various screens (voice workspace, editor, approval screen, settings)
    and provides the overall application structure including:
    - Dark theme styling
    - Menu bar
    - Status bar
    - Central widget management
    - Window lifecycle events
    """

    # Window constants
    WINDOW_TITLE = "VOXA — Voice-to-WhatsApp Assistant"
    WINDOW_WIDTH = 1200
    WINDOW_HEIGHT = 800
    MINIMUM_WIDTH = 900
    MINIMUM_HEIGHT = 600

    # Menu identifiers
    MENU_FILE = "File"
    MENU_VIEW = "View"
    MENU_HELP = "Help"

    MENU_EXIT = "Exit"
    MENU_SETTINGS = "Settings"
    MENU_ABOUT = "About"

    def __init__(self, *args, **kwargs) -> None:
        """Initialize the main application window.

        Sets up the main window structure including:
        - Window title and geometry
        - Dark theme application
        - Menu bar configuration
        - Status bar setup
        - Central widget placeholder
        """
        super().__init__(*args, **kwargs)

        # Initialize state before UI setup
        self._is_quitting = False

        # Configure main window
        self._setup_window()

        # Create menu bar
        self._create_menu_bar()

        # Create status bar
        self._create_status_bar()

        # Set up central widget (will be replaced by screens)
        self._central_widget = None
        self.setCentralWidget(None)

        # Setup logging/minimal init
        self._log_initialization()

    def _setup_window(self) -> None:
        """Configure the main window geometry and basic properties."""
        self.setWindowTitle(self.WINDOW_TITLE)
        self.resize(self.WINDOW_WIDTH, self.WINDOW_HEIGHT)
        self.setMinimumSize(self.MINIMUM_WIDTH, self.MINIMUM_HEIGHT)

        # Apply dark theme stylesheet
        self.setStyleSheet(self._get_dark_stylesheet())

    def _get_dark_stylesheet(self) -> str:
        """Get the dark theme stylesheet for the application.

        Returns:
            Stylesheet string applying dark theme to the main window.
        """
        return """
            QMainWindow, QWidget {
                background-color: #2b2b2b;
                color: #e8e8e8;
            }
            QMenuBar {
                background-color: #353535;
                color: #ffffff;
                padding: 5px;
            }
            QMenuBar::item:selected {
                background-color: #0969da;
                color: #ffffff;
            }
            QMenu {
                background-color: #353535;
                color: #ffffff;
                border: 1px solid #555555;
            }
            QMenu::item:selected {
                background-color: #0969da;
                color: #ffffff;
            }
            QStatusBar {
                background-color: #353535;
                color: #cccccc;
                border-top: 1px solid #555555;
            }
            QTextEdit {
                background-color: #1f1f1f;
                color: #f2f2f2;
                border: 1px solid #454545;
                border-radius: 6px;
                padding: 8px;
                selection-background-color: #0969da;
                selection-color: #ffffff;
            }
            QComboBox {
                background-color: #353535;
                color: #ffffff;
                border: 1px solid #555555;
                border-radius: 5px;
                padding: 5px 8px;
            }
            QComboBox:hover {
                border-color: #777777;
            }
            QComboBox QAbstractItemView {
                background-color: #353535;
                color: #ffffff;
                selection-background-color: #0969da;
                border: 1px solid #555555;
            }
            QPushButton {
                background-color: #3a3a3a;
                color: #ffffff;
                border: 1px solid #555555;
                border-radius: 5px;
                padding: 6px 12px;
            }
            QPushButton:hover {
                background-color: #474747;
            }
            QPushButton:disabled {
                background-color: #303030;
                color: #808080;
            }
            QPushButton:checked {
                background-color: #0969da;
                border-color: #0969da;
            }
            QLabel {
                color: #e8e8e8;
            }
        """

    def _create_menu_bar(self) -> None:
        """Create the application's menu bar.

        Creates the File, View, and Help menus with appropriate actions.
        """
        menu_bar = self.menuBar()

        # File menu
        file_menu = menu_bar.addMenu(self.MENU_FILE)

        exit_action = QAction("E&xit", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.setStatusTip("Exit the application")
        exit_action.triggered.connect(self._on_exit)
        file_menu.addAction(exit_action)

        # View menu (placeholder for future UI switching)
        view_menu = menu_bar.addMenu(self.MENU_VIEW)

        # Help menu
        help_menu = menu_bar.addMenu(self.MENU_HELP)

        about_action = QAction("&About", self)
        about_action.setStatusTip("About VOXA")
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

        # Settings action in Tools (could be moved to View menu later)
        # For now, we'll add it as a sub-item or separate mechanism
        # settings_action = QAction("&Settings", self)
        # settings_action.setStatusTip("Open application settings")
        # help_menu.addAction(settings_action)

    def _create_status_bar(self) -> None:
        """Create and configure the status bar."""
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

        # Initialize with ready message
        self.status_bar.showMessage("VOXA Ready — Ctrl+Shift+V to start")

    def set_central_widget(self, widget) -> None:
        """Install the main workspace widget.

        Args:
            widget: The QWidget to display as the central content.
        """
        self._central_widget = widget
        self.setCentralWidget(widget)

    def _on_exit(self) -> None:
        """Handle the Exit action triggered from the menu."""
        self._is_quitting = True
        # Allow central widgets to clean up
        self.close()

    def quit_now(self) -> None:
        """Close the window without the exit-confirmation dialog."""
        self._is_quitting = True
        self.close()

    def closeEvent(self, event) -> None:
        """Handle the window close event.

        The draft lives in memory only, so there is nothing to save or
        confirm.  Accepting immediately also keeps programmatic shutdown
        (Ctrl+C, ``QApplication.quit()``) from blocking on a dialog.
        """
        self._is_quitting = True
        event.accept()
        super().closeEvent(event)

    def _show_about(self) -> None:
        """Display the About message box."""
        QMessageBox.about(
            self,
            "About VOXA",
            "<b>VOXA — Voice-to-WhatsApp Assistant</b><br/><br/>"
            "Version 0.1.0<br/><br/>"
            "A Windows desktop application that allows users "
            "to compose WhatsApp messages using their voice.<br/><br/>"
            "Copyright &copy; 2026 VOXA Project. All rights reserved."
        )

    def _log_initialization(self) -> None:
        """Log the initialization of the main window."""
        import logging
        logging.getLogger(__name__).info(
            "VOXA main window initialized: %s",
            self.windowTitle(),
        )

    def update_status(self, message: str) -> None:
        """Update the status bar message.

        Args:
            message: The message to display in the status bar.
        """
        if hasattr(self, 'status_bar') and self.status_bar is not None:
            self.status_bar.showMessage(message)
        else:
            # Fallback: print to console
            print(f"STATUS: {message}")

    def set_recording_status(self, is_recording: bool) -> None:
        """Set the recording status in the UI.

        Args:
            is_recording: True if currently recording, False otherwise.
        """
        if is_recording:
            self.update_status("Recording in progress — Press Ctrl+Shift+V to stop")
        else:
            self.update_status("VOXA Ready — Ctrl+Shift+V to start")

    def set_microphone_status(self, microphone_name: str | None) -> None:
        """Set the microphone status in the UI.

        Args:
            microphone_name: Name of the selected microphone, or None if not selected.
        """
        if microphone_name:
            self.status_bar.showMessage(
                f"Microphone: {microphone_name}"
            )
        else:
            self.status_bar.showMessage("Microphone: Not selected")