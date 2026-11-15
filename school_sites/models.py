from django.conf import settings
from django.db import models
from django.utils.text import slugify

class School(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=120, unique=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="owned_school_sites")
    description = models.TextField(blank=True)
    logo = models.ImageField(upload_to="school_sites/logos/", blank=True, null=True)
    hero = models.ImageField(upload_to="school_sites/heroes/", blank=True, null=True)
    theme_color = models.CharField(max_length=7, default="#16803c")
    published = models.BooleanField(default=False)
    verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.name

class Membership(models.Model):
    ROLES = [(x,x.title()) for x in ("owner","admin","editor","teacher")]
    school = models.ForeignKey(School, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="school_site_memberships")
    role = models.CharField(max_length=20, choices=ROLES)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["school","user"],name="school_site_unique_member")]

class SchoolPage(models.Model):
    school = models.ForeignKey(School,on_delete=models.CASCADE,related_name="pages")
    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=120)
    body = models.TextField(blank=True, help_text="Plain text; rendered safely")
    published = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["school","slug"],name="school_site_unique_page")]

class Announcement(models.Model):
    school = models.ForeignKey(School,on_delete=models.CASCADE,related_name="announcements")
    title = models.CharField(max_length=180)
    body = models.TextField()
    published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

class SchoolDomain(models.Model):
    school = models.ForeignKey(School,on_delete=models.CASCADE,related_name="domains")
    hostname = models.CharField(max_length=253,unique=True,help_text="Lowercase hostname only; no port or scheme")
    verification_token = models.CharField(max_length=80,blank=True)
    verified = models.BooleanField(default=False)
    tls_ready = models.BooleanField(default=False)
    primary = models.BooleanField(default=False)
    def save(self,*args,**kwargs):
        self.hostname=self.hostname.strip().lower().rstrip('.')
        super().save(*args,**kwargs)

class SchoolAppSettings(models.Model):
    school = models.OneToOneField(School,on_delete=models.CASCADE,related_name="app_settings")
    app_name = models.CharField(max_length=120)
    short_name = models.CharField(max_length=30)
    icon_192 = models.ImageField(upload_to="school_sites/icons/",blank=True,null=True)
    icon_512 = models.ImageField(upload_to="school_sites/icons/",blank=True,null=True)
    enabled = models.BooleanField(default=True)


class SchoolDesign(models.Model):
    school = models.OneToOneField(School, on_delete=models.CASCADE, related_name="design")
    font_family = models.CharField(max_length=80, default="system-ui")
    header_text = models.CharField(max_length=180, blank=True)
    footer_text = models.CharField(max_length=200, blank=True)
    show_universities = models.BooleanField(default=True)
    show_bursaries = models.BooleanField(default=True)
    show_jobs = models.BooleanField(default=True)
    opportunity_limit = models.PositiveSmallIntegerField(default=6)

class PageBlock(models.Model):
    TYPES = [(v,v.title()) for v in ("heading", "paragraph", "image", "button", "divider", "universities", "bursaries", "jobs")]
    page = models.ForeignKey(SchoolPage, on_delete=models.CASCADE, related_name="blocks")
    kind = models.CharField(max_length=20, choices=TYPES)
    content = models.TextField(blank=True)
    link = models.CharField(max_length=400, blank=True)
    position = models.PositiveIntegerField(default=0)
    class Meta:
        ordering = ["position", "pk"]
