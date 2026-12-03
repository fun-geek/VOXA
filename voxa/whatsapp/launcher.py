"""Open WhatsApp with a prepared message — deliberately never send it.

Two delivery paths are supported:

* the WhatsApp Desktop URI scheme (``whatsapp://send?...``), and
* WhatsApp Web (``https://web.whatsapp.com/send?...``) as a fallback.

WhatsApp fills its compose box with the text; the user still has to choose a
recipient (unless one was supplied) and press Send.  VOXA has no code path
that submits a message, and it never reads WhatsApp credentials or chats.
"""

from __future__ import annotations

import logging
import os
import urllib.parse
import webbrowser
from dataclasses import dataclass
from typing import Callable, Optional

logger = logging.getLogger(__name__)

# WhatsApp accepts up to 65,536 characters per message.  Refuse anything
# larger instead of silently truncating the user's text.
MAX_MESSAGE_CHARS = 65_536

MIN_PHONE_DIGITS = 7
MAX_PHONE_DIGITS = 15

DESKTOP_SCHEME = "whatsapp://send"
WEB_URL = "https://web.whatsapp.com/send"


def normalize_phone(raw: Optional[str]) -> str:
    """Return a WhatsApp-ready phone number, or ``""`` when none is given.

    Args:
        raw: User input such as ``"+91 98765 43210"`` or ``"0044 7700 900123"``.

    Returns:
        Digits only, including the country code (for example ``"919876543210"``).
        An empty string means "no specific recipient".

    Raises:
        ValueError: If the number contains unexpected characters or has an
            implausible length.
    """
    if raw is None:
        return ""

    text = raw.strip()
    if not text:
        return ""

    cleaned = text.replace(" ", "").replace("-", "").replace("(", "")
    cleaned = cleaned.replace(")", "").replace(".", "")

    if cleaned.startswith("+"):
        cleaned = cleaned[1:]
    elif cleaned.startswith("00"):
        # International access prefix used in many countries.
        cleaned = cleaned[2:]

    if not cleaned.isdigit():
        raise ValueError(
            "A phone number may only contain digits, spaces, dashes, "
            "brackets and an optional leading +."
        )

    if not (MIN_PHONE_DIGITS <= len(cleaned) <= MAX_PHONE_DIGITS):
        raise ValueError(
            f"A phone number needs {MIN_PHONE_DIGITS}-{MAX_PHONE_DIGITS} digits "
            "including the country code (for example 919876543210)."
        )

    return cleaned


def _query_string(text: str, phone: Optional[str]) -> str:
    """Build the encoded query string shared by the desktop and web URLs."""
    params: dict[str, str] = {}
    digits = normalize_phone(phone)
    if digits:
        params["phone"] = digits
    params["text"] = text
    return urllib.parse.urlencode(params, quote_via=urllib.parse.quote)


def build_whatsapp_uri(text: str, phone: Optional[str] = None) -> str:
    """Build a ``whatsapp://`` URI that opens the desktop app.

    Args:
        text: Message body to prefill.
        phone: Optional recipient number (country code included).

    Returns:
        The URI as a string.  The message is URL-encoded, so newlines and
        emoji survive the trip.
    """
    return f"{DESKTOP_SCHEME}?{_query_string(text, phone)}"


def build_whatsapp_web_url(text: str, phone: Optional[str] = None) -> str:
    """Build a WhatsApp Web URL that prefills the compose box."""
    return f"{WEB_URL}?{_query_string(text, phone)}"


@dataclass(frozen=True)
class LaunchResult:
    """Outcome of asking the OS to open WhatsApp.

    Attributes:
        success: Whether a WhatsApp window was requested successfully.
        method: ``"desktop"``, ``"web"`` or ``"none"``.
        target: The URI or URL that was opened.
        error: Human-readable reason when ``success`` is False.
    """

    success: bool
    method: str
    target: Optional[str] = None
    error: Optional[str] = None


def _open_desktop_uri(uri: str) -> None:
    """Hand a ``whatsapp://`` URI to Windows.

    ``os.startfile`` raises ``OSError`` when no application is registered for
    the scheme, which the caller treats as "use WhatsApp Web instead".
    """
    starter = getattr(os, "startfile", None)
    if starter is None:  # pragma: no cover - only on non-Windows platforms
        raise OSError("This platform has no application URI handler")
    starter(uri)


def is_desktop_available() -> bool:
    """Return True when Windows has a working ``whatsapp://`` handler.

    A leftover protocol key with no command (for example after uninstalling
    WhatsApp Desktop) would otherwise make Windows show its "choose an app"
    dialog instead of falling back to WhatsApp Web.
    """
    if os.name != "nt":
        return False

    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CLASSES_ROOT, r"whatsapp\shell\open\command"
        ) as key:
            command, _ = winreg.QueryValueEx(key, "")
    except OSError:
        return False

    return bool(command and command.strip())


def _open_web_url(url: str) -> bool:
    """Open ``url`` in the user's default browser."""
    return bool(webbrowser.open(url, new=2))


class WhatsAppLauncher:
    """Open WhatsApp with a draft, falling back to the browser.

    The opener functions are injectable so the logic can be tested without
    launching a real application.
    """

    def __init__(
        self,
        *,
        prefer_desktop: bool = True,
        desktop_opener: Optional[Callable[[str], None]] = None,
        web_opener: Optional[Callable[[str], bool]] = None,
        desktop_available: Optional[Callable[[], bool]] = None,
    ) -> None:
        self._prefer_desktop = prefer_desktop
        self._desktop_opener = desktop_opener or _open_desktop_uri
        self._web_opener = web_opener or _open_web_url
        self._desktop_available = desktop_available or is_desktop_available

    def open(
        self,
        text: str,
        phone: Optional[str] = None,
        *,
        prefer_desktop: Optional[bool] = None,
    ) -> LaunchResult:
        """Open WhatsApp with ``text`` prefilled but not sent.

        Args:
            text: The message to place in WhatsApp's compose box.
            phone: Optional recipient number.  When omitted the user picks
                the chat inside WhatsApp.
            prefer_desktop: Override the launcher's default.  When the
                desktop app is not installed the browser fallback is used.

        Returns:
            A :class:`LaunchResult`; never raises for user-input problems.
        """
        if not isinstance(text, str) or not text.strip():
            return LaunchResult(False, "none", None, "The message is empty.")

        if len(text) > MAX_MESSAGE_CHARS:
            return LaunchResult(
                False,
                "none",
                None,
                f"The message is too long ({len(text):,} characters; "
                f"WhatsApp allows {MAX_MESSAGE_CHARS:,}).",
            )

        try:
            digits = normalize_phone(phone)
        except ValueError as exc:
            return LaunchResult(False, "none", None, str(exc))

        desktop_uri = build_whatsapp_uri(text, digits or None)
        web_url = build_whatsapp_web_url(text, digits or None)

        use_desktop = self._prefer_desktop if prefer_desktop is None else prefer_desktop

        if use_desktop and not self._desktop_available():
            logger.info(
                "WhatsApp Desktop is not registered on this system; "
                "using WhatsApp Web"
            )
            use_desktop = False

        if use_desktop:
            try:
                self._desktop_opener(desktop_uri)
            except Exception as exc:  # noqa: BLE001 - fall back to the browser
                logger.info(
                    "WhatsApp Desktop is unavailable (%s); using WhatsApp Web", exc
                )
            else:
                logger.info("Opened WhatsApp Desktop with %d characters", len(text))
                return LaunchResult(True, "desktop", desktop_uri)

        try:
            opened = self._web_opener(web_url)
        except Exception as exc:  # noqa: BLE001 - report instead of crashing
            logger.warning("Could not open WhatsApp Web: %s", exc)
            return LaunchResult(
                False, "web", web_url, f"Could not open the browser: {exc}"
            )

        if opened is False:
            return LaunchResult(
                False,
                "web",
                web_url,
                "The web browser refused to open WhatsApp Web.",
            )

        logger.info("Opened WhatsApp Web with %d characters", len(text))
        return LaunchResult(True, "web", web_url)
