"""Form field that verifies a Redeyed Sentinel CAPTCHA server-side.

Add it to any Django form::

    from redeyed_captcha import SentinelField

    class ContactForm(forms.Form):
        ...
        captcha = SentinelField()

On submit the field reads the ``sentinel-token`` hidden input that sentinel.js
injected, then POSTs it to ``{BASE_URL}/sentinel/siteverify`` with the per-site
secret key in the JSON body (reCAPTCHA/Turnstile style). Verification passes
only when the response JSON has ``success === true``.

Fail-open policy: if the keys are not configured the field accepts the
submission so forms are never blocked by missing setup.
"""

from __future__ import annotations

import ipaddress
import json
import urllib.error
import urllib.request

from django import forms
from django.core.exceptions import ValidationError

from . import conf
from .widgets import SentinelWidget

#: Single, friendly, non-intimidating failure message.
FAILURE_MESSAGE = "Human verification failed — please try again."

#: How long (seconds) to wait on the Sentinel verify endpoint.
VERIFY_TIMEOUT = 10

#: ``request.META`` keys checked, in order of trust, to find the visitor's IP.
CLIENT_IP_META_KEYS = (
    "HTTP_CF_CONNECTING_IP",
    "HTTP_X_FORWARDED_FOR",
    "HTTP_X_REAL_IP",
    "REMOTE_ADDR",
)


def client_ip_from_request(request) -> str | None:
    """Resolve the visitor's IP from ``request.META`` in a proxy-aware way.

    Checks, in order of trust, ``HTTP_CF_CONNECTING_IP``, the first entry of
    ``HTTP_X_FORWARDED_FOR``, ``HTTP_X_REAL_IP``, then ``REMOTE_ADDR``, and
    returns the first value that parses as a valid IP address. This makes the
    ``remoteip`` forwarded to Sentinel match the address that actually solved
    the challenge when Django sits behind Cloudflare or a reverse proxy, rather
    than the proxy's own ``REMOTE_ADDR``.

    Returns ``None`` when no candidate is a valid IP (or ``request`` exposes no
    ``META``).
    """
    meta = getattr(request, "META", None) or {}
    for key in CLIENT_IP_META_KEYS:
        raw = meta.get(key)
        if not raw:
            continue
        # X-Forwarded-For may be a comma-separated chain; the first entry is the
        # original client.
        candidate = str(raw).split(",")[0].strip()
        if not candidate:
            continue
        try:
            ipaddress.ip_address(candidate)
        except ValueError:
            continue
        return candidate
    return None


class SentinelField(forms.Field):
    """A form field backed by the Redeyed Sentinel CAPTCHA.

    The field itself carries no user-facing label and is not "required" in the
    usual sense — the human signal is the verified token, not typed input.
    """

    widget = SentinelWidget

    #: Optional client IP forwarded to Sentinel as ``remoteip``. An explicitly
    #: set value always wins. When left as ``None`` and a :attr:`request` is
    #: available, the IP is resolved proxy-aware via
    #: :func:`client_ip_from_request`. Callers may still set it directly, e.g.
    #: ``field.client_ip = request.META["REMOTE_ADDR"]``, before validation.
    client_ip: str | None = None

    #: Optional request whose ``META`` resolves :attr:`client_ip` proxy-aware
    #: when ``client_ip`` was not set explicitly. Callers can set
    #: ``form.fields["captcha"].request = request`` before validation to forward
    #: the true visitor IP even behind Cloudflare / a reverse proxy.
    request = None

    def __init__(self, *args, **kwargs):
        # The visible widget has no label/help by default; callers can override.
        kwargs.setdefault("label", "")
        kwargs.setdefault("required", False)
        super().__init__(*args, **kwargs)

    def clean(self, value):
        """Validate the submitted Sentinel token server-side.

        ``value`` is the ``sentinel-token`` string (or ``None``) supplied by the
        widget's ``value_from_datadict``.
        """
        # Inert mode: no keys -> fail open, accept the submission.
        if not conf.is_configured():
            return ""

        token = (value or "").strip()
        if not token:
            raise ValidationError(FAILURE_MESSAGE, code="invalid")

        if not self._verify(token):
            raise ValidationError(FAILURE_MESSAGE, code="invalid")

        return token

    def _resolve_client_ip(self) -> str | None:
        """Effective ``remoteip`` for verification.

        An explicitly-set :attr:`client_ip` always wins; otherwise it is
        resolved proxy-aware from :attr:`request` when one was provided.
        """
        if self.client_ip:
            return self.client_ip
        if self.request is not None:
            return client_ip_from_request(self.request)
        return None

    # -- server-side verification -------------------------------------------

    def _verify(self, token: str) -> bool:
        """POST the token to the Sentinel verify endpoint. True iff it passed.

        Uses the reCAPTCHA/Turnstile-style ``siteverify`` flow: the per-site
        secret key authenticates the call in the JSON body — no API-key header.

        Network/parse errors are treated as a failed verification (fail closed
        once keys are present), but never raise out of validation.
        """
        url = "{}/sentinel/siteverify".format(conf.get_base_url())
        body_data = {"secret": conf.get_secret_key(), "response": token}
        remoteip = (self._resolve_client_ip() or "").strip()
        if remoteip:
            body_data["remoteip"] = remoteip
        payload = json.dumps(body_data).encode("utf-8")

        request = urllib.request.Request(url, data=payload, method="POST")
        request.add_header("Content-Type", "application/json")
        request.add_header("Accept", "application/json")

        try:
            with urllib.request.urlopen(request, timeout=VERIFY_TIMEOUT) as resp:
                body = resp.read().decode("utf-8")
        except (urllib.error.URLError, OSError, ValueError):
            return False

        try:
            data = json.loads(body)
        except (ValueError, TypeError):
            return False

        return self._passed(data)

    @staticmethod
    def _passed(data) -> bool:
        """True when the response JSON has top-level ``success === true``.

        The Sentinel ``siteverify`` response looks like::

            {"success": true|false, "outcome": "...", "score": N}
        """
        if not isinstance(data, dict):
            return False
        return data.get("success") is True
