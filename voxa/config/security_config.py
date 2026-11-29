"""VOXA Security Configuration.

Defines security-related constants and settings for the VOXA application.
This includes permissions, sensitive data handling, and security defaults.
"""

from __future__ import annotations

import os
from pathlib import Path


# Security constants
SENSITIVE_KEYWORDS = [
    "password",
    "token",
    "cookie",
    "credential",
    "secret",
]

# Never log these categories
NEVER_LOG = [
    "complete message contents",
    "raw audio",
    "whatsapp credentials",
    "session tokens",
    "private conversation contents",
    "microphone audio data",
]

# Temporary file settings
TEMP_AUDIO_MAX_AGE_SECONDS = 300  # 5 minutes
TEMP_DIR_PREFIX = "voxa_temp_"

# Permission defaults
DEFAULT_RECORDING_PERMISSION = "denied"
DEFAULT_CLIPBOARD_PERMISSION = "granted"

# Audit logging configuration
AUDIT_LOG_ENABLED = True
AUDIT_SENSITIVE_FIELDS = {
    "message_content": False,
    "audio_data": False,
    "recipient": True,
    "approval_status": True,
}


def is_sensitive_keyword(text: str) -> bool:
    """Check if text contains sensitive keywords.

    Args:
        text: The text to check.

    Returns:
        True if the text contains sensitive keywords, False otherwise.
    """
    text_lower = text.lower()
    return any(keyword in text_lower for keyword in SENSITIVE_KEYWORDS)


def should_never_log(category: str) -> bool:
    """Check if a log category should never be recorded.

    Args:
        category: The log category to check.

    Returns:
        True if the category should never be logged, False otherwise.
    """
    return category in NEVER_LOG


def get_temp_dir() -> Path:
    """Get the application's temporary directory path.

    Returns:
        Path object pointing to the temporary directory.
    """
    app_data = Path(os.getenv("APPDATA", Path.home()))
    temp_dir = app_data / "VOXA" / "temp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    return temp_dir


def is_allowed_log_entry(category: str) -> bool:
    """Validate that a log entry category is allowed.

    Args:
        category: The category to validate.

    Returns:
        True if the category is allowed for logging, False if it should never be logged.
    """
    return not should_never_log(category)