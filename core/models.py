from django.conf import settings
from django.db import models
from django.core.cache import cache

class AppearancePreference(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="appearance_preference")
    theme = models.CharField(max_length=10, choices=[("light", "Light"), ("dark", "Dark"), ("system", "System")], default="system")
    updated_at = models.DateTimeField(auto_now=True)



class SiteBranding(models.Model):
    """Single row. Edit it in Django admin."""
    site_name = models.CharField(max_length=60, default='OppoGlobe')
    logo = models.ImageField(upload_to='branding/', blank=True, null=True,
                             help_text='Square PNG/SVG/WebP, at least 128x128.')
    fallback_letter = models.CharField(max_length=2, default='O',
                                       help_text='Shown if no logo is uploaded.')
    favicon = models.ImageField(upload_to='branding/', blank=True, null=True)
    show_site_name = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Site branding'
        verbose_name_plural = 'Site branding'

    def save(self, *args, **kwargs):
        self.pk = 1                      # force a single row
        super().save(*args, **kwargs)
        cache.delete('site_branding')

    def delete(self, *args, **kwargs):
        cache.delete('site_branding')
        super().delete(*args, **kwargs)

    def __str__(self):
        return self.site_name