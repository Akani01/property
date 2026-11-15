from django.contrib import admin
from .models import School,Membership,SchoolPage,Announcement,SchoolDomain,SchoolAppSettings

@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display=('name','slug','verified','published')
    list_filter=('verified','published')
    search_fields=('name','slug')
admin.site.register([Membership,SchoolPage,Announcement,SchoolDomain,SchoolAppSettings])
