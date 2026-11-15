from django.conf import settings
from django.core.exceptions import DisallowedHost
from django.http import Http404
from django.urls import set_urlconf
from .models import SchoolDomain

class SchoolDomainMiddleware:
    """Use after AuthenticationMiddleware; enable only behind trusted TLS/domain ingress.

    Django ALLOWED_HOSTS must still validate the Host header. The ingress must
    accept ONLY provisioned customer hostnames; never use an unrestricted wildcard.
    """
    def __init__(self,get_response): self.get_response=get_response
    def __call__(self,request):
        host=request.get_host().split(':')[0].lower().rstrip('.')
        domain=SchoolDomain.objects.select_related('school').filter(hostname=host,verified=True,tls_ready=True,school__published=True).first()
        request.school_site_domain=domain
        if domain:
            request.urlconf='school_sites.domain_urls'
            set_urlconf(request.urlconf)
        try: return self.get_response(request)
        finally: set_urlconf(None)
