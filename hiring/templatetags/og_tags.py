"""
Put this file at:  benta/hiring/templatetags/og_tags.py
(also make sure  benta/hiring/templatetags/__init__.py  exists, even if empty)

Why: with ManifestStaticFilesStorage, {% static %} raises
"Missing staticfiles manifest entry" for any file collectstatic hasn't seen,
which turns the whole page into a 500. This tag falls back to the plain,
un-hashed URL instead, so the page still renders (and, under runserver with
DEBUG=True, the image is still served by the staticfiles finders).
"""
from django import template
from django.conf import settings
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def og_static(path):
    try:
        return static(path)
    except ValueError:
        base = getattr(settings, "STATIC_URL", None) or "/static/"
        if not base.endswith("/"):
            base += "/"
        return base + str(path).lstrip("/")