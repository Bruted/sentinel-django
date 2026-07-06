# Redeyed Sentinel CAPTCHA for Django

Add friendly, privacy-respecting human verification to your Django forms with
[Redeyed Sentinel](https://redeyed.com). A drop-in form field renders the
Sentinel widget and verifies the result server-side.

**Free to install.** The integration stays inert until you add your keys —
no keys means the widget renders nothing and the field fails open, so your
forms keep working while you get set up.

## Install

```bash
pip install redeyed-sentinel-django
```

Add the app to `INSTALLED_APPS`:

```python
# settings.py
INSTALLED_APPS = [
    # ...
    "redeyed_captcha",
]
```

## Configure

Grab a **Site Key** and a **Secret Key** from the Redeyed Lab:
**Sentinel → Sites**. The Site Key is public (it renders the widget); the
Secret Key is shown once when you create the site — copy it somewhere safe.
Then add them to your settings:

```python
# settings.py
REDEYED_SENTINEL = {
    "SITE_KEY":   "pk_your_public_site_key",   # public, renders the widget
    "SECRET_KEY": "sk_your_secret_key",        # secret, verifies server-side
    "BASE_URL":   "https://redeyed.com",       # optional, this is the default

    # Optional widget customization (project-wide defaults; all optional):
    "WIDGET":     "behavioral",  # data-widget: behavioral|checkbox|press_hold|image_pick|…
    "THEME":      "auto",        # data-theme:  auto|light|dark
    "SCHEME":     "default",     # data-scheme: colour scheme
    "DIFFICULTY": "medium",      # data-difficulty: easy|medium|hard|max or 1-6
}
```

Override any of these per form by passing them to the widget:

```python
from redeyed_captcha import SentinelField
from redeyed_captcha.widgets import SentinelWidget

captcha = SentinelField(widget=SentinelWidget(widget="press_hold", difficulty="hard"))
```

`difficulty` only *raises* the challenge strength above the adaptive baseline —
a risky visitor is always challenged hard regardless.

Keep `SECRET_KEY` secret — load it from an environment variable in production:

```python
import os

REDEYED_SENTINEL = {
    "SITE_KEY":   os.environ["REDEYED_SENTINEL_SITE_KEY"],
    "SECRET_KEY": os.environ["REDEYED_SENTINEL_SECRET_KEY"],
}
```

> Until both `SITE_KEY` and `SECRET_KEY` are set the field is **inert**: nothing
> renders and verification passes automatically (fail open). Forms are never
> blocked by missing configuration.

## Use it in a form

```python
from django import forms
from redeyed_captcha import SentinelField


class ContactForm(forms.Form):
    name = forms.CharField()
    email = forms.EmailField()
    message = forms.CharField(widget=forms.Textarea)
    captcha = SentinelField()
```

Render the form normally in your template:

```html
<form method="post">
  {% csrf_token %}
  {{ form.as_p }}
  <button type="submit">Send</button>
</form>
```

The field renders the Sentinel loader script and a
`<div class="sentinel-captcha" data-sitekey="...">` mount point. The widget
script injects a hidden `sentinel-token` input, and on submit the field POSTs
that token to `{BASE_URL}/sentinel/siteverify` with your `SECRET_KEY` in the
JSON body (reCAPTCHA/Turnstile style — no API-key header). If verification
fails the form raises:

> Human verification failed — please try again.

## How verification works

| Step   | Detail |
|--------|--------|
| Render | Loads `{BASE_URL}/sentinel.js` once and a `sentinel-captcha` div using your `SITE_KEY`. |
| Submit | Reads the hidden `sentinel-token` injected by the widget. |
| Verify | `POST {BASE_URL}/sentinel/siteverify` with JSON body `{"secret": "{SECRET_KEY}", "response": "<token>"}` (plus optional `"remoteip"`). No `X-Api-Key` header. |
| Pass   | Only when the JSON response `{"success": …, "outcome": …, "score": …}` has `success === true`. |

To forward the visitor's IP as `remoteip`, bind the request to the field before
validation — this reads the real client IP proxy-aware (Cloudflare →
`X-Forwarded-For` → `X-Real-IP` → `REMOTE_ADDR`):

```python
form.fields["captcha"].bind_request(request)
```

This matters behind a proxy/CDN: if `remoteip` isn't the address that actually
solved the challenge, the token won't match and the form fails even though the
visitor "verified". You can still assign `field.client_ip` a raw IP string
directly; invalid values are simply dropped from the verify call.

## Requirements

- Python 3.9+
- Django 4.2+

No third-party HTTP dependency — verification uses the Python standard library
(`urllib`).

## Changelog

### 1.0.2
- Send a proxy-aware `remoteip` on verification so the token matches the IP that
  solved the challenge (fixes "Verified but form fails" behind proxies/CDNs).
  New `SentinelField.bind_request(request)` helper reads the real client IP
  (Cloudflare → `X-Forwarded-For` → `X-Real-IP` → `REMOTE_ADDR`, validated), and
  `_verify` now accepts an optional `remoteip`. Only valid IPs are sent.

### 1.0.1
- Verification now uses the reCAPTCHA/Turnstile-style `siteverify` flow. The
  per-site **Secret Key** authenticates the call in the request body — the
  developer API key and `X-Api-Key` header are gone. Rename the setting
  `API_KEY` → `SECRET_KEY`; `POST {BASE_URL}/sentinel/siteverify` with body
  `{"secret": "…", "response": "…"}` (plus optional `remoteip`).

### 1.0.0
- Initial release.

## License

MIT © 2026 Redeyed Corporation
