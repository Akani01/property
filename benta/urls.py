# benta/urls.py
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.http import HttpResponseRedirect
from education import views as education_views
from hiring import views as hiring_views
from django.http import FileResponse, Http404
from django.conf import settings
from core.views import ads_txt
from emailapp.views import email_studio_page
import os


from django.http import JsonResponse

def assetlinks(request):
    return JsonResponse(
        [
            {
                "relation": [
                    "delegate_permission/common.handle_all_urls"
                ],
                "target": {
                    "namespace": "android_app",
                    "package_name": "za.co.oppoglobe.twa",
                    "sha256_cert_fingerprints": [
                        "20:80:FB:C2:1E:FF:8B:0E:D7:46:A9:28:2A:68:32:83:1C:7E:3E:9D:B7:B4:1C:B0:FA:FF:A3:28:14:72:08:59"
                    ]
                }
            }
        ],
        safe=False
    )

    
def assetlinks(request):
    path = os.path.join(settings.BASE_DIR, "assetlinks.json")
    if not os.path.exists(path):
        raise Http404("assetlinks.json not found")
    return FileResponse(open(path, "rb"), content_type="application/json")

urlpatterns = [
    # ============================================================
    # CUSTOM PWA MANIFEST — registered FIRST so it wins
    # ============================================================
    path('manifest.json', hiring_views.pwa_manifest, name='custom_pwa_manifest'),
    path(".well-known/assetlinks.json", assetlinks),
    path("", include("oppo_seo.urls")),
    path('admin/', admin.site.urls),
    path('schools/', include('school_sites.urls')),
    path('', include('hiring.urls')),
    path(".well-known/assetlinks.json", assetlinks, name="assetlinks"),
    path('carwash/', include('carwash.urls')),
    path('', include('pwa.urls')),
    path('', include('realestate.urls')),
    path('pricecheck/', include('pricecheck.urls')),
    path('api/', include('realestate.urls')),
    path('', include('core.urls')),
    path("ads.txt", ads_txt, name="ads_txt"),
    # Education HTML pages
    path('education/', education_views.education_home, name='education_home'),
    path('education/bursary/<int:pk>/', education_views.bursary_detail, name='education_bursary_detail'),
    path('education/university/<int:pk>/', education_views.university_detail, name='education_university_detail'),
    path('education/school/<int:pk>/', education_views.school_detail, name='education_school_detail'),
    path('education/paper/<int:pk>/', education_views.paper_detail, name='education_paper_detail'),
    path('education/news/<int:pk>/', education_views.news_detail, name='education_news_detail'),

    path('accounts/', include('allauth.urls')),
    path('api/education/', include('education.urls')),
    path('api/emailapp/', include('emailapp.urls')),
    path('emailapp/', email_studio_page, name='email_studio'),

    # Redirect /api/notifications/*
    path('api/notifications/', lambda request: HttpResponseRedirect('/notifications/api/notifications/')),
    path('api/notifications/<path:path>', lambda request, path: HttpResponseRedirect(f'/notifications/api/notifications/{path}')),

    path('', include('ads.urls')),
    path('notifications/', include('notifications.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)