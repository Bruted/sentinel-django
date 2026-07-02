"""Configuration access for the Redeyed Sentinel CAPTCHA app.

Reads the ``REDEYED_SENTINEL`` dict from Django settings::

    REDEYED_SENTINEL = {
        "SITE_KEY":   "pk_...",        # public, renders the widget
        "SECRET_KEY": "sk_...",        # secret, authenticates the verify call
        "BASE_URL":   "https://redeyed.com",
    }

Both keys come from the Redeyed Lab -> Sentinel -> Sites (the Secret Key is
shown once). Any missing value resolves to an empty string (BASE_URL falls
back to the default). When SITE_KEY or SECRET_KEY is empty the integration is
"inert": the widget renders nothing useful and verification fails *open* so
forms keep working until the site owner adds their keys.
"""

from __future__ import annotations

from django.conf import settings

#: Default Sentinel endpoint. Override with REDEYED_SENTINEL["BASE_URL"].
DEFAULT_BASE_URL = "https://redeyed.com"


def _config() -> dict:
    return getattr(settings, "REDEYED_SENTINEL", {}) or {}


def get_site_key() -> str:
    """Public site key used to render the widget."""
    return str(_config().get("SITE_KEY", "") or "").strip()


def get_secret_key() -> str:
    """Per-site secret key, sent as the ``secret`` field of the verify call."""
    return str(_config().get("SECRET_KEY", "") or "").strip()


def get_base_url() -> str:
    """Base URL of the Sentinel service (no trailing slash)."""
    base = str(_config().get("BASE_URL", "") or "").strip()
    return (base or DEFAULT_BASE_URL).rstrip("/")


def is_configured() -> bool:
    """True only when both the site key and secret key are present.

    When this returns False the integration is inert and verification fails
    open (returns "passed") so forms are never blocked by missing config.
    """
    return bool(get_site_key() and get_secret_key())
