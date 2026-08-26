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
    "WIDGET":     "adaptive",  # data-widget: adaptive|all|behavioral|pow|press_hold|text_math|
                               #   image_puzzle|rotate_align|image_pick|relational_scene|
                               #   motion_track|light_shadow|shape_match|count_match
    "THEME":      "auto",        # data-theme:  auto|light|dark
    "SCHEME":     "default",     # data-scheme: colour scheme
    "DIFFICULTY": "medium",      # data-difficulty: easy|medium|hard|max or 1-6
    "WIDTH":      "full",        # data-width: fixed widget width, e.g. full|100%|340px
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

To forward the visitor's IP as `remoteip`, hand the field the request before
validation and it resolves the IP proxy-aware (CF-Connecting-IP →
X-Forwarded-For → X-Real-IP → REMOTE_ADDR), so it matches the address that
actually solved the challenge even behind Cloudflare or a reverse proxy:

```python
form.fields["captcha"].request = request
```

An explicitly set `client_ip` still wins
(`form.fields["captcha"].client_ip = "203.0.113.7"`), and the resolver is also
exposed for direct use:

```python
from redeyed_captcha import client_ip_from_request

ip = client_ip_from_request(request)  # str or None
```

## Requirements

- Python 3.9+
- Django 4.2+

No third-party HTTP dependency — verification uses the Python standard library
(`urllib`).

## Changelog

### 1.0.3
- Documented every available `WIDGET` value, including the new **Object match** 3D challenge (`shape_match`) and the `relational_scene`, `motion_track` and `light_shadow` reasoning challenges.
- Removed `checkbox` from the widget types — it was never a real Sentinel challenge and silently fell back to the site default. Use `behavioral` for the one-click checkbox, or `adaptive` to let Sentinel choose by risk.

### 1.0.2
- Send proxy-aware `remoteip` on verification (CF-Connecting-IP /
  X-Forwarded-For / X-Real-IP / REMOTE_ADDR) so it matches the IP that solved
  the challenge. Set `field.request = request` before validation to have the
  field resolve it, or call the new exported `client_ip_from_request(request)`
  helper directly. An explicitly set `client_ip` still wins.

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
