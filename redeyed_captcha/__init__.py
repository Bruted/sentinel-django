"""Redeyed Sentinel CAPTCHA integration for Django.

Free to install. Inert until you set ``REDEYED_SENTINEL`` keys in your Django
settings (grab them from the Redeyed Lab -> Developer -> Sentinel Sites + API
Keys). Without keys the field fails open so your forms keep working.
"""

from .fields import SentinelField
from .widgets import SentinelWidget

__all__ = ["SentinelField", "SentinelWidget"]
__version__ = "1.0.0"

default_app_config = "redeyed_captcha.apps.RedeyedCaptchaConfig"
