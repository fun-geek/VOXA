"""WhatsApp hand-off.

Opens WhatsApp with a prepared message so the user can review it and press
Send themselves.  Nothing is ever sent automatically and no WhatsApp
credentials or chat history are touched.
"""

from .launcher import (
    LaunchResult,
    WhatsAppLauncher,
    build_whatsapp_uri,
    build_whatsapp_web_url,
    is_desktop_available,
    normalize_phone,
)

__all__ = [
    "LaunchResult",
    "WhatsAppLauncher",
    "build_whatsapp_uri",
    "build_whatsapp_web_url",
    "is_desktop_available",
    "normalize_phone",
]
