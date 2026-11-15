from django import forms
from .models import School, SchoolPage, Announcement, SchoolAppSettings

class SchoolForm(forms.ModelForm):
    class Meta:
        model=School
        fields=["name","slug","description","theme_color","logo","hero"]
    def clean_theme_color(self):
        import re
        value=self.cleaned_data["theme_color"]
        if not re.fullmatch(r"#[0-9a-fA-F]{6}",value): raise forms.ValidationError("Use a six-digit hex colour")
        return value

class PageForm(forms.ModelForm):
    class Meta:
        model=SchoolPage
        fields=["title","slug","body","published"]

class AnnouncementForm(forms.ModelForm):
    class Meta:
        model=Announcement
        fields=["title","body","published"]

class AppForm(forms.ModelForm):
    class Meta:
        model=SchoolAppSettings
        fields=["app_name","short_name","icon_192","icon_512","enabled"]

from .models import SchoolDesign, PageBlock
class DesignForm(forms.ModelForm):
    class Meta:
        model = SchoolDesign
        fields = ["font_family", "header_text", "footer_text", "show_universities", "show_bursaries", "show_jobs", "opportunity_limit"]
    def clean_opportunity_limit(self):
        return min(self.cleaned_data["opportunity_limit"], 24)

class BlockForm(forms.ModelForm):
    class Meta:
        model = PageBlock
        fields = ["kind", "content", "link", "position"]

    def clean_link(self):
        from urllib.parse import urlsplit
        value = self.cleaned_data.get("link", "").strip()
        if value:
            parts = urlsplit(value)
            if parts.scheme and parts.scheme not in ("https", "http"):
                raise forms.ValidationError("Only HTTPS, HTTP or local paths are allowed")
            if not parts.scheme and (not value.startswith("/") or value.startswith("//")):
                raise forms.ValidationError("Use a full HTTPS URL or a local /path")
        return value
