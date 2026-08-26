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

#: ``request.META`` keys checked, in order, for the visitor's real IP address.
#: Proxy/CDN headers win over ``REMOTE_ADDR`` because behind a proxy the latter
#: is only the proxy's own address — sending that as ``remoteip`` would never
#: match the IP that actually solved the challenge, and the token would be
#: rejected ("verified but the form still fails").
_CLIENT_IP_META_KEYS = (
    "HTTP_CF_CONNECTING_IP",  # Cloudflare
    "HTTP_X_FORWARDED_FOR",   # standard proxy chain; first entry is the client
    "HTTP_X_REAL_IP",         # common nginx reverse-proxy header
    "REMOTE_ADDR",            # direct connection / last-resort fallback
)


def _valid_ip(value: str | None) -> str | None:
    """Return ``value`` trimmed when it parses as a real IP address, else ``None``."""
    candidate = (value or "").strip()
    if not candidate:
        return None
    try:
        ipaddress.ip_address(candidate)
    except ValueError:
        return None
    return candidate


def client_ip_from_request(request) -> str | None:
    """Best-effort real client IP from a Django ``request`` (proxy/CDN aware).

    Walks :data:`_CLIENT_IP_META_KEYS` in order — Cloudflare, the first
    ``X-Forwarded-For`` hop, ``X-Real-IP`` and finally ``REMOTE_ADDR`` — and
    returns the first value that validates as a real IP address, or ``None``
    when nothing usable is found.
    """
    meta = getattr(request, "META", None) or {}
    for key in _CLIENT_IP_META_KEYS:
        raw = meta.get(key) or ""
        if key == "HTTP_X_FORWARDED_FOR" and raw:
            raw = raw.split(",")[0]
        ip = _valid_ip(raw)
        if ip:
            return ip
    return None


class SentinelField(forms.Field):
    """A form field backed by the Redeyed Sentinel CAPTCHA.

    The field itself carries no user-facing label and is not "required" in the
    usual sense — the human signal is the verified token, not typed input.
    """

    widget = SentinelWidget

    #: Optional client IP forwarded to Sentinel as ``remoteip`` so the token is
    #: matched against the address that solved the challenge. Set it proxy-aware
    #: with :meth:`bind_request` (recommended) or assign a raw IP string
    #: directly; anything that is not a valid IP is dropped from the verify call.
    client_ip: str | None = None

    #: Backwards compatibility with 1.0.2, which resolved the IP from a request
    #: assigned here rather than through :meth:`bind_request`. Setting it still
    #: works and is still proxy-aware; ``bind_request`` is the documented path
    #: because it validates the address at the moment it is bound instead of at
    #: verification time, when there is nowhere useful to report the failure.
    request = None

    def __init__(self, *args, **kwargs):
        # The visible widget has no label/help by default; callers can override.
        kwargs.setdefault("label", "")
        kwargs.setdefault("required", False)
        super().__init__(*args, **kwargs)

    def bind_request(self, request):
        """Record the visitor's real IP from a Django ``request`` for verification.

        Reads the client address proxy-aware (Cloudflare / ``X-Forwarded-For`` /
        ``X-Real-IP`` / ``REMOTE_ADDR``) and stashes it on the field so the
        verify call can send it as ``remoteip``. Returns ``self`` for chaining;
        call it before the form is validated::

            form.fields["captcha"].bind_request(request)
        """
        self.client_ip = client_ip_from_request(request)
        return self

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

    def _verify(self, token: str, remoteip: str | None = None) -> bool:
        """POST the token to the Sentinel verify endpoint. True iff it passed.

        Uses the reCAPTCHA/Turnstile-style ``siteverify`` flow: the per-site
        secret key authenticates the call in the JSON body — no API-key header.

        ``remoteip`` defaults to the IP recorded on the field (see
        :meth:`bind_request`). It is only sent when it validates as a real IP so
        Sentinel matches the token against the address that solved the
        challenge, not the server's own address behind a proxy/CDN.

        Network/parse errors are treated as a failed verification (fail closed
        once keys are present), but never raise out of validation.
        """
        url = "{}/sentinel/siteverify".format(conf.get_base_url())
        body_data = {"secret": conf.get_secret_key(), "response": token}
        # Explicit argument wins, then a bound IP, then the 1.0.2 `request`
        # attribute — so upgrading from 1.0.2 keeps forwarding the visitor's
        # real address instead of silently falling back to the proxy's.
        if remoteip is None:
            remoteip = self.client_ip
            if remoteip is None and self.request is not None:
                remoteip = client_ip_from_request(self.request)
        remoteip = _valid_ip(remoteip)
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
