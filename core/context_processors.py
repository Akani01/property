# core/context_processors.py
from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.cache import cache
from django.templatetags.static import static

from .models import SiteBranding


def google_maps_api_key(request):
    """Add Google Maps API key to all templates"""
    return {
        'GOOGLE_MAPS_API_KEY': getattr(settings, 'GOOGLE_MAPS_API_KEY', ''),
        'ENABLE_GOOGLE_MAPS': getattr(settings, 'ENABLE_GOOGLE_MAPS', False),
    }


def _static_if_exists(path):
    try:
        return static(path) if finders.find(path) else ''
    except Exception:
        return ''


def branding(request):
    # No caching in DEBUG, so changes show up immediately
    data = None if settings.DEBUG else cache.get('site_branding')

    if data is None:
        b = SiteBranding.objects.first()

        logo = (b.logo.url if b and b.logo else '') or _static_if_exists('oppoglobe/logo.png')
        favicon = (
            (b.favicon.url if b and b.favicon else '')
            or _static_if_exists('oppoglobe/favicon.png')
            or logo
        )

        data = {
            'name': b.site_name if b else 'OppoGlobe',
            'logo_url': logo,
            'favicon_url': favicon,
            'letter': (b.fallback_letter if b else 'O') or 'O',
            'show_name': b.show_site_name if b else True,
        }

        if not settings.DEBUG:
            cache.set('site_branding', data, 300)

    return {'branding': data}