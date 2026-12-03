"""Review dialog shown before VOXA opens WhatsApp.

The dialog is the explicit approval step: it previews the exact text, lets the
user add an optional recipient and choose Desktop vs Web.  It has no Send
button — the message can only be sent inside WhatsApp by the user.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from voxa.whatsapp.launcher import is_desktop_available, normalize_phone


class WhatsAppPreviewDialog(QDialog):
    """Preview and approve a WhatsApp hand-off."""

    def __init__(
        self,
        message: str,
        *,
        phone: str = "",
        prefer_desktop: bool = True,
        desktop_available: bool | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self._message = message
        self._copy_only = False
        if desktop_available is None:
            desktop_available = is_desktop_available()
        self._desktop_available = desktop_available

        self.setWindowTitle("Open in WhatsApp")
        self.setModal(True)
        self.setMinimumSize(580, 500)

        self._build_ui(phone=phone, prefer_desktop=prefer_desktop)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def _build_ui(self, *, phone: str, prefer_desktop: bool) -> None:
        self.setStyleSheet(
            "QDialog { background-color: #2b2b2b; color: #e8e8e8; }"
            "QLabel { color: #e8e8e8; }"
            "QCheckBox { color: #e8e8e8; }"
            "QPushButton { background-color: #3a3a3a; color: #ffffff; "
            "border: 1px solid #555555; border-radius: 5px; padding: 6px 12px; }"
            "QPushButton:hover { background-color: #474747; }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        title = QLabel("Ready to open WhatsApp")
        title.setStyleSheet("font-size: 17px; font-weight: 700; color: #ffffff;")
        layout.addWidget(title)

        info = QLabel(
            "VOXA will place this text in WhatsApp's message box. "
            "It never sends anything — you choose the chat and press Send "
            "inside WhatsApp."
        )
        info.setWordWrap(True)
        info.setStyleSheet("color: #b8b8b8; font-size: 12px;")
        layout.addWidget(info)

        # --- Message preview -------------------------------------------
        preview_label = QLabel("Message")
        preview_label.setStyleSheet(
            "color: #88c0d0; font-weight: 600; font-size: 12px;"
        )
        layout.addWidget(preview_label)

        self._preview = QPlainTextEdit()
        self._preview.setPlainText(self._message)
        self._preview.setReadOnly(True)
        self._preview.setMinimumHeight(180)
        self._preview.setStyleSheet(
            "QPlainTextEdit { background-color: #1f1f1f; color: #f2f2f2; "
            "border: 1px solid #454545; border-radius: 6px; padding: 8px; }"
        )
        layout.addWidget(self._preview, 1)

        self._count_label = QLabel()
        self._count_label.setStyleSheet("color: #8a8a8a; font-size: 11px;")
        self._update_count()
        layout.addWidget(self._count_label)

        # --- Recipient --------------------------------------------------
        phone_label = QLabel("Recipient (optional)")
        phone_label.setStyleSheet(
            "color: #88c0d0; font-weight: 600; font-size: 12px;"
        )
        layout.addWidget(phone_label)

        self._phone_edit = QLineEdit(phone)
        self._phone_edit.setPlaceholderText(
            "Country code + number, e.g. 919876543210 — leave empty to pick a chat"
        )
        self._phone_edit.setStyleSheet(
            "QLineEdit { background-color: #353535; color: #ffffff; "
            "border: 1px solid #555555; border-radius: 5px; padding: 6px 8px; }"
        )
        layout.addWidget(self._phone_edit)

        # --- Desktop preference ----------------------------------------
        self._desktop_check = QCheckBox("Open the WhatsApp Desktop app")
        self._desktop_check.setChecked(prefer_desktop and self._desktop_available)
        self._desktop_check.setEnabled(self._desktop_available)
        if self._desktop_available:
            self._desktop_check.setToolTip(
                "If WhatsApp Desktop is not installed, VOXA opens WhatsApp Web instead."
            )
        else:
            self._desktop_check.setText(
                "WhatsApp Desktop not detected — WhatsApp Web will open"
            )
            self._desktop_check.setToolTip(
                "Install WhatsApp Desktop to use the app; for now the hand-off "
                "opens WhatsApp Web."
            )
        layout.addWidget(self._desktop_check)

        # --- Buttons ----------------------------------------------------
        button_row = QHBoxLayout()
        button_row.setSpacing(8)

        copy_button = QPushButton("Copy only")
        copy_button.setToolTip("Copy the text and close without opening WhatsApp")
        copy_button.clicked.connect(self._on_copy_only)
        button_row.addWidget(copy_button)

        button_row.addStretch(1)

        cancel_button = QPushButton("Cancel")
        cancel_button.clicked.connect(self.reject)
        button_row.addWidget(cancel_button)

        self._open_button = QPushButton("Open WhatsApp")
        self._open_button.setDefault(True)
        self._open_button.setStyleSheet(
            "QPushButton { background-color: #0969da; color: white; "
            "font-weight: 600; padding: 7px 18px; border-radius: 5px; }"
            "QPushButton:hover { background-color: #085acc; }"
        )
        self._open_button.clicked.connect(self._on_open)
        button_row.addWidget(self._open_button)

        layout.addLayout(button_row)

    # ------------------------------------------------------------------
    # Results
    # ------------------------------------------------------------------

    def message(self) -> str:
        """Return the approved message text."""
        return self._message

    def phone(self) -> str:
        """Return the recipient field as entered (may be empty)."""
        return self._phone_edit.text().strip()

    def prefer_desktop(self) -> bool:
        """Return whether the user wants the desktop app."""
        return self._desktop_check.isChecked()

    def copy_only(self) -> bool:
        """Return True when the user chose "Copy only" instead of opening."""
        return self._copy_only

    # ------------------------------------------------------------------
    # Slots
    # ------------------------------------------------------------------

    def _on_open(self) -> None:
        try:
            normalize_phone(self._phone_edit.text())
        except ValueError as exc:
            QMessageBox.warning(self, "Check the phone number", str(exc))
            self._phone_edit.setFocus()
            return

        self._copy_only = False
        self.accept()

    def _on_copy_only(self) -> None:
        self._copy_only = True
        self.accept()

    def _update_count(self) -> None:
        count = len(self._message)
        self._count_label.setText(
            f"{count:,} character{'s' if count != 1 else ''}"
        )
