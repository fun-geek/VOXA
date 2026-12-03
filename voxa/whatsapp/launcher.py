"""Open WhatsApp with a prepared message — deliberately never send it.

Two delivery paths are supported:

* the WhatsApp Desktop URI scheme (``whatsapp://send?...``), and
* WhatsApp Web (``https://web.whatsapp.com/send?...``) as a fallback.

WhatsApp fills its compose box with the text; the user still has to choose a
recipient (unless one was supplied) and press Send.  VOXA has no code path
that submits a message, and it never reads WhatsApp credentials or chats.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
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

# ShellExecuteEx flags/constants.
_SEE_MASK_FLAG_NO_UI = 0x00000400
_SW_SHOWNORMAL = 1


class _SHELLEXECUTEINFOW(ctypes.Structure):
    """Minimal SHELLEXECUTEINFOW for a UI-free protocol launch."""

    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("fMask", wintypes.DWORD),
        ("hwnd", wintypes.HWND),
        ("lpVerb", wintypes.LPCWSTR),
        ("lpFile", wintypes.LPCWSTR),
        ("lpParameters", wintypes.LPCWSTR),
        ("lpDirectory", wintypes.LPCWSTR),
        ("nShow", ctypes.c_int),
        ("hInstApp", wintypes.HINSTANCE),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", wintypes.LPCWSTR),
        ("hkeyClass", wintypes.HANDLE),
        ("dwHotKey", wintypes.DWORD),
        ("hIcon", wintypes.HANDLE),
        ("hProcess", wintypes.HANDLE),
    ]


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
    """Hand a ``whatsapp://`` URI to Windows without showing error dialogs.

    ``ShellExecuteExW`` with ``SEE_MASK_FLAG_NO_UI`` handles both classic
    Win32 installs and Microsoft Store packages (which register the protocol
    in their AppX manifest instead of ``shell\\open\\command``).  If nothing
    can handle the link it raises ``OSError`` so the caller can fall back to
    WhatsApp Web instead of showing Windows' "choose an app" prompt.
    """
    if os.name != "nt":  # pragma: no cover - only on non-Windows platforms
        raise OSError("This platform has no application URI handler")

    info = _SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = _SEE_MASK_FLAG_NO_UI
    info.lpVerb = "open"
    info.lpFile = uri
    info.nShow = _SW_SHOWNORMAL

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(_SHELLEXECUTEINFOW)]
    shell32.ShellExecuteExW.restype = wintypes.BOOL

    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        code = ctypes.get_last_error()
        raise OSError(code, "Windows could not open the WhatsApp link")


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
    ) -> None:
        self._prefer_desktop = prefer_desktop
        self._desktop_opener = desktop_opener or _open_desktop_uri
        self._web_opener = web_opener or _open_web_url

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
