"""Tests for the WhatsApp hand-off.

These tests never open a real browser or WhatsApp window: the launcher
accepts injectable opener functions.
"""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pytest

from voxa.whatsapp.launcher import (
    MAX_MESSAGE_CHARS,
    WhatsAppLauncher,
    build_whatsapp_uri,
    build_whatsapp_web_url,
    normalize_phone,
)


class TestNormalizePhone:
    """Phone numbers must become plain international digits."""

    def test_plain_digits_are_kept(self) -> None:
        assert normalize_phone("919876543210") == "919876543210"

    def test_formatting_and_plus_are_removed(self) -> None:
        assert normalize_phone("+91 98765-43210") == "919876543210"
        assert normalize_phone("(+44) 7700 900123") == "447700900123"

    def test_double_zero_prefix_is_removed(self) -> None:
        assert normalize_phone("0044 7700 900123") == "447700900123"

    def test_empty_input_is_allowed(self) -> None:
        assert normalize_phone("") == ""
        assert normalize_phone(None) == ""
        assert normalize_phone("   ") == ""

    def test_letters_are_rejected(self) -> None:
        with pytest.raises(ValueError):
            normalize_phone("call me maybe")

    def test_too_short_is_rejected(self) -> None:
        with pytest.raises(ValueError):
            normalize_phone("12345")

    def test_too_long_is_rejected(self) -> None:
        with pytest.raises(ValueError):
            normalize_phone("1" * 16)


class TestWhatsAppUrls:
    """URL building must encode arbitrary message text."""

    def test_desktop_uri_contains_text_and_scheme(self) -> None:
        uri = build_whatsapp_uri("hello world")
        assert uri.startswith("whatsapp://send?")
        assert "text=hello%20world" in uri

    def test_desktop_uri_includes_phone(self) -> None:
        uri = build_whatsapp_uri("hi", "+91 98765 43210")
        query = parse_qs(urlparse(uri).query)
        assert query["phone"] == ["919876543210"]
        assert query["text"] == ["hi"]

    def test_web_url_and_phone(self) -> None:
        url = build_whatsapp_web_url("hi", "447700900123")
        assert url.startswith("https://web.whatsapp.com/send?")
        query = parse_qs(urlparse(url).query)
        assert query["phone"] == ["447700900123"]
        assert query["text"] == ["hi"]

    def test_newlines_and_emoji_round_trip(self) -> None:
        text = "Line one\nLine two 👍🏽\nReady?"
        url = build_whatsapp_web_url(text)
        assert " " not in url
        assert "\n" not in url
        query = parse_qs(urlparse(url).query)
        assert query["text"] == [text]

    def test_no_phone_means_no_phone_parameter(self) -> None:
        query = parse_qs(urlparse(build_whatsapp_web_url("hi")).query)
        assert "phone" not in query


class TestWhatsAppLauncher:
    """The launcher opens WhatsApp but must never send anything."""

    @staticmethod
    def _launcher(prefer_desktop=True, desktop=None, web=None, available=True):
        calls = {"desktop": [], "web": []}

        def desktop_opener(uri):
            calls["desktop"].append(uri)
            if desktop is not None:
                desktop(uri)

        def web_opener(url):
            calls["web"].append(url)
            return True if web is None else web(url)

        return (
            WhatsAppLauncher(
                prefer_desktop=prefer_desktop,
                desktop_opener=desktop_opener,
                web_opener=web_opener,
                desktop_available=lambda: available,
            ),
            calls,
        )

    def test_empty_message_is_rejected(self) -> None:
        launcher, calls = self._launcher()
        result = launcher.open("   ")
        assert result.success is False
        assert "empty" in (result.error or "").lower()
        assert calls == {"desktop": [], "web": []}

    def test_too_long_message_is_rejected(self) -> None:
        launcher, _ = self._launcher()
        result = launcher.open("x" * (MAX_MESSAGE_CHARS + 1))
        assert result.success is False
        assert result.method == "none"

    def test_invalid_phone_returns_failure_instead_of_raising(self) -> None:
        launcher, calls = self._launcher()
        result = launcher.open("hello", "not-a-number")
        assert result.success is False
        assert "phone" in (result.error or "").lower()
        assert calls == {"desktop": [], "web": []}

    def test_desktop_is_preferred(self) -> None:
        launcher, calls = self._launcher()
        result = launcher.open("hello")
        assert result.success is True
        assert result.method == "desktop"
        assert len(calls["desktop"]) == 1
        assert calls["web"] == []

    def test_missing_desktop_app_falls_back_to_web(self) -> None:
        def desktop_fails(_uri):
            raise OSError("no association")

        launcher, calls = self._launcher(desktop=desktop_fails)
        result = launcher.open("hello", "919876543210")
        assert result.success is True
        assert result.method == "web"
        assert len(calls["desktop"]) == 1
        assert len(calls["web"]) == 1
        assert "web.whatsapp.com" in calls["web"][0]

    def test_unregistered_desktop_skips_the_handler(self) -> None:
        """An empty whatsapp:// key must not trigger the Windows app picker."""
        launcher, calls = self._launcher(available=False)
        result = launcher.open("hello")
        assert result.success is True
        assert result.method == "web"
        assert calls["desktop"] == []
        assert len(calls["web"]) == 1

    def test_web_only_mode_skips_desktop(self) -> None:
        launcher, calls = self._launcher(prefer_desktop=False)
        result = launcher.open("hello")
        assert result.success is True
        assert result.method == "web"
        assert calls["desktop"] == []

    def test_per_call_desktop_override(self) -> None:
        launcher, calls = self._launcher(prefer_desktop=True)
        result = launcher.open("hello", prefer_desktop=False)
        assert result.method == "web"
        assert calls["desktop"] == []

    def test_browser_refusal_is_reported(self) -> None:
        launcher, _ = self._launcher(
            prefer_desktop=False,
            web=lambda _url: False,
        )
        result = launcher.open("hello")
        assert result.success is False
        assert result.method == "web"
        assert "refused" in (result.error or "").lower()

    def test_browser_exception_is_reported(self) -> None:
        def web_raises(_url):
            raise RuntimeError("browser exploded")

        launcher, _ = self._launcher(prefer_desktop=False, web=web_raises)
        result = launcher.open("hello")
        assert result.success is False
        assert "browser exploded" in (result.error or "")

    def test_launcher_has_no_send_interface(self) -> None:
        """Guard against future automation: there must be no send() API."""
        assert not hasattr(WhatsAppLauncher, "send")
        assert not hasattr(WhatsAppLauncher, "send_message")
