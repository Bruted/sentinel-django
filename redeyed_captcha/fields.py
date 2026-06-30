"""Form field that verifies a Redeyed Sentinel CAPTCHA server-side.

Add it to any Django form::

    from redeyed_captcha import SentinelField

    class ContactForm(forms.Form):
        ...
        captcha = SentinelField()

On submit the field reads the ``sentinel-token`` hidden input that sentinel.js
injected, then POSTs it to ``{BASE_URL}/api/v1/verify`` with the secret API key
in the ``X-Api-Key`` header. Verification passes only when the response JSON has
``data.success === true`` (or top-level ``success === true``).

Fail-open policy: if the keys are not configured the field accepts the
submission so forms are never blocked by missing setup.
"""

from __future__ import annotations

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


class SentinelField(forms.Field):
    """A form field backed by the Redeyed Sentinel CAPTCHA.

    The field itself carries no user-facing label and is not "required" in the
    usual sense — the human signal is the verified token, not typed input.
    """

    widget = SentinelWidget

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

    # -- server-side verification -------------------------------------------

    def _verify(self, token: str) -> bool:
        """POST the token to the Sentinel verify endpoint. True iff it passed.

        Network/parse errors are treated as a failed verification (fail closed
        once keys are present), but never raise out of validation.
        """
        url = "{}/api/v1/verify".format(conf.get_base_url())
        payload = json.dumps(
            {"site_key": conf.get_site_key(), "token": token}
        ).encode("utf-8")

        request = urllib.request.Request(url, data=payload, method="POST")
        request.add_header("X-Api-Key", conf.get_api_key())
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
        """True when ``data.success === true`` OR top-level ``success === true``."""
        if not isinstance(data, dict):
            return False
        inner = data.get("data")
        if isinstance(inner, dict) and inner.get("success") is True:
            return True
        return data.get("success") is True
