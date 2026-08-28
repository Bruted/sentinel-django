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
from django.utils.html import format_html, format_html_join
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

    def __init__(self, attrs=None, *, widget=None, theme=None, scheme=None, difficulty=None, width=None, widget_steps=None):
        """Optional per-widget overrides for the visual/challenge attributes.

        Each maps to a ``data-*`` attribute on the mount div and falls back to
        the project-wide default in ``REDEYED_SENTINEL`` when not given:

            SentinelWidget(widget="press_hold", theme="dark", difficulty="hard")
        """
        super().__init__(attrs)
        self.widget = widget
        self.theme = theme
        self.scheme = scheme
        self.difficulty = difficulty
        self.widget_steps = widget_steps
        self.width = width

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

        # Per-widget value overrides the project-wide default from settings.
        options = {
            "widget": self.widget or conf.get_widget(),
            "theme": self.theme or conf.get_theme(),
            "scheme": self.scheme or conf.get_scheme(),
            "difficulty": self.difficulty or conf.get_difficulty(),
            # Rendered as data-widget-steps by the mapping below.
            "widget-steps": self.widget_steps or conf.get_widget_steps(),
            "width": self.width or conf.get_width(),
        }
        # Only emit the data-* attributes that have a value; every value is
        # escaped by format_html_join.
        data_attrs = format_html_join(
            "",
            ' data-{}="{}"',
            ((key, value) for key, value in options.items() if value),
        )

        # format_html escapes every interpolated value, including the site key
        # and script URL, so untrusted config can never break out of markup.
        return format_html(
            '<script src="{}" async></script>'
            '<div class="sentinel-captcha" data-sitekey="{}"{}></div>',
            script_src,
            site_key,
            data_attrs,
        )
