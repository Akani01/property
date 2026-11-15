from django.urls import path, include
from . import views
urlpatterns=[
 path("schools/",include("school_sites.urls")),
 path("",views.public_home,name="school_domain_home"),
 path("manifest.webmanifest",views.manifest,name="school_domain_manifest"),
 path("sw.js",views.service_worker,name="school_domain_sw"),
 path("pages/<slug:page_slug>/",views.public_page,name="school_domain_page"),
]
