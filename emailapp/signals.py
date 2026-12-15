"""Connect published content across OppoGlobe to Email Studio audiences."""
from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver

from education.models import Bursary, EducationNews, QuestionPaper
from hiring.models import JobListing, BlogPost
from realestate.models import Property
from pricecheck.models import Offer
from .notifications import queue_content_notification


def _remember_previous(sender, instance, field):
    if instance.pk:
        instance._email_previous_value = sender.objects.filter(pk=instance.pk).values_list(field, flat=True).first()
    else:
        instance._email_previous_value = None


@receiver(pre_save, sender=EducationNews, dispatch_uid="emailapp_educationnews_pre")
def education_news_pre_save(sender, instance, **kwargs):
    _remember_previous(sender, instance, "is_published")


@receiver(post_save, sender=EducationNews, dispatch_uid="emailapp_educationnews_post")
def education_news_published(sender, instance, created, **kwargs):
    if instance.is_published and (created or instance._email_previous_value is False):
        queue_content_notification(
            category="news", subject=f"Education news: {instance.title}",
            summary=instance.summary or instance.content[:500],
            url=f"{_site_url()}/education/news/{instance.pk}/",
        )


@receiver(pre_save, sender=QuestionPaper, dispatch_uid="emailapp_questionpaper_pre")
def question_paper_pre_save(sender, instance, **kwargs):
    _remember_previous(sender, instance, "is_public")


@receiver(post_save, sender=QuestionPaper, dispatch_uid="emailapp_questionpaper_post")
def question_paper_uploaded(sender, instance, created, **kwargs):
    if instance.is_public and (created or instance._email_previous_value is False):
        queue_content_notification(
            category="education", subject=f"New study resource: {instance.title}",
            summary=f"{instance.subject.name} — {instance.grade.name}, {instance.year}. {instance.description[:350]}",
            url=f"{_site_url()}/education/paper/{instance.pk}/",
        )


@receiver(pre_save, sender=Bursary, dispatch_uid="emailapp_bursary_pre")
def bursary_pre_save(sender, instance, **kwargs):
    _remember_previous(sender, instance, "is_active")


@receiver(post_save, sender=Bursary, dispatch_uid="emailapp_bursary_post")
def bursary_created(sender, instance, created, **kwargs):
    if instance.is_active and (created or instance._email_previous_value is False):
        queue_content_notification(
            category="education", subject=f"New bursary: {instance.title}",
            summary=instance.description[:500], url=f"{_site_url()}/education/bursary/{instance.pk}/",
        )


@receiver(pre_save, sender=BlogPost, dispatch_uid="emailapp_blog_pre")
def blog_post_pre_save(sender, instance, **kwargs):
    _remember_previous(sender, instance, "is_published")


@receiver(post_save, sender=BlogPost, dispatch_uid="emailapp_blog_post")
def blog_post_published(sender, instance, created, **kwargs):
    if instance.is_published and (created or instance._email_previous_value is False):
        queue_content_notification(
            category="news", subject=f"OppoGlobe news: {instance.title}",
            summary=instance.excerpt or instance.content[:450],
            url=f"{_site_url()}/blog/{instance.slug}/",
        )


@receiver(pre_save, sender=JobListing, dispatch_uid="emailapp_job_pre")
def job_pre_save(sender, instance, **kwargs):
    _remember_previous(sender, instance, "status")


@receiver(post_save, sender=JobListing, dispatch_uid="emailapp_job_post")
def job_published(sender, instance, created, **kwargs):
    if instance.status == "published" and (created or instance._email_previous_value != "published"):
        queue_content_notification(
            category="jobs", subject=f"New job: {instance.title}",
            summary=f"{instance.title} at {instance.company_name} — {instance.location}. {instance.position_summary[:350]}",
            url=f"{_site_url()}/jobs/{instance.listing_reference}/",
        )


@receiver(pre_save, sender=Property, dispatch_uid="emailapp_property_pre")
def property_pre_save(sender, instance, **kwargs):
    if instance.pk:
        instance._email_was_published = sender.objects.filter(pk=instance.pk).values_list("is_active", "is_online").first()
    else:
        instance._email_was_published = (False, False)


@receiver(post_save, sender=Property, dispatch_uid="emailapp_property_post")
def property_published(sender, instance, created, **kwargs):
    was_published = bool(instance._email_was_published and all(instance._email_was_published))
    if instance.is_active and instance.is_online and (created or not was_published):
        queue_content_notification(
            category="properties", subject=f"New property: {instance.title}",
            summary=f"{instance.title} in {instance.city}. {instance.description[:350]}",
            url=f"{_site_url()}/properties/{instance.pk}/",
        )


@receiver(post_save, sender=Offer, dispatch_uid="emailapp_pricecheck_offer_post")
def pricecheck_item_created(sender, instance, created, **kwargs):
    if created and instance.available:
        product = instance.product
        queue_content_notification(
            category="items", subject=f"New PriceCheck item: {product.name}",
            summary=f"{product.name} at {instance.retailer.name}: {instance.currency} {instance.price}.",
            url=f"{_site_url()}/pricecheck/products/{product.pk}/share/",
        )


def _site_url():
    from django.conf import settings
    return settings.SITE_URL.rstrip("/")
