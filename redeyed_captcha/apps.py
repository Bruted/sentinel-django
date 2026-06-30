"""Django AppConfig for the Redeyed Sentinel CAPTCHA app."""

from __future__ import annotations

from django.apps import AppConfig


class RedeyedCaptchaConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "redeyed_captcha"
    verbose_name = "Redeyed Sentinel CAPTCHA"
