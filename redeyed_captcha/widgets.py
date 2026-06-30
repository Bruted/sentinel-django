"""Form widget that renders the Redeyed Sentinel CAPTCHA.

The widget emits, once per form:

* ``<script src="{BASE_URL}/sentinel.js" async></script>`` -- loaded once.
* ``<div class="sentinel-captcha" data-sitekey="{SITE_KEY}"></div>`` -- the
  mount point. The Sentinel script injects a hidden ``sentinel-token`` input
  into the surrounding form, which the field reads back on submit.

If no site key is configured the widget renders nothing, keeping the form
clean while the integration is inert.
"""

from __future__ import annotations

from django import forms
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from . import conf


class SentinelWidget(forms.Widget):
    """Renders the Sentinel loader script and the captcha mount div.

    This is a display-only widget: the real submitted value (the
    ``sentinel-token`` hidden input) is injected client-side by sentinel.js and
    read back by :class:`redeyed_captcha.fields.SentinelField`.
    """

    #: Hidden input name that sentinel.js populates and the field validates.
    token_field_name = "sentinel-token"

    # The widget is not a real text input; it never renders the bound value.
    is_hidden = False

    def value_from_datadict(self, data, files, name):
        """Pull the token sentinel.js injected, not this widget's own name."""
        return data.get(self.token_field_name)

    def value_omitted_from_data(self, data, files, name):
        # The token always lives under ``sentinel-token``, never ``name``.
        return self.token_field_name not in data

    def render(self, name, value, attrs=None, renderer=None):
        site_key = conf.get_site_key()

        # Inert: no site key configured -> render nothing.
        if not site_key:
            return mark_safe("")

        base_url = conf.get_base_url()
        script_src = "{}/sentinel.js".format(base_url)

        # format_html escapes every interpolated value, including the site key
        # and script URL, so untrusted config can never break out of markup.
        return format_html(
            '<script src="{}" async></script>'
            '<div class="sentinel-captcha" data-sitekey="{}"></div>',
            script_src,
            site_key,
        )
