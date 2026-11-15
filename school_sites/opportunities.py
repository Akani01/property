from django.utils import timezone
from education.models import University, Bursary
from hiring.models import JobListing

def opportunity_context(school):
    try:
        design = school.design
    except SchoolDesign.DoesNotExist:
        design = None
    limit = min(max(getattr(design, "opportunity_limit", 6), 1), 24)
    return {
        "universities": University.objects.filter(is_active=True).order_by("name")[:limit] if getattr(design, "show_universities", True) else University.objects.none(),
        "bursaries": Bursary.objects.filter(is_active=True, closing_date__gte=timezone.localdate()).order_by("closing_date")[:limit] if getattr(design, "show_bursaries", True) else Bursary.objects.none(),
        "jobs": JobListing.objects.filter(status="published", apply_by__gte=timezone.localdate()).order_by("apply_by")[:limit] if getattr(design, "show_jobs", True) else JobListing.objects.none(),
    }

from .models import SchoolDesign
