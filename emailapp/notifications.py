"""Send opt-in, category-targeted notifications for newly published content."""
import logging
from html import escape

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.utils import timezone

from .models import EmailCampaign, EmailDelivery, EmailSubscriber

logger = logging.getLogger(__name__)


def send_content_notification(*, category, subject, summary, url):
    """Create an auditable campaign and send it to active, opted-in subscribers."""
    allowed = {value for value, _label in EmailSubscriber.CATEGORY_CHOICES}
    if category not in allowed:
        logger.warning("Skipping email notification for unsupported category %s", category)
        return None

    subscribers = list(
        EmailSubscriber.objects.filter(is_active=True).only(
            "id", "email", "full_name", "categories", "unsubscribe_token"
        )
    )
    recipients = [
        subscriber for subscriber in subscribers
        if category in (subscriber.categories or []) or "general" in (subscriber.categories or [])
    ]
    if not recipients:
        logger.info("No opted-in recipients for %s notification", category)
        return None

    campaign = EmailCampaign.objects.create(
        subject=subject[:200], category=category,
        body_text=f"{summary}\n\nRead more: {url}",
        body_html=f'<p>{escape(summary)}</p><p><a href="{escape(url, quote=True)}">Read more</a></p>',
        status="sending", recipient_count=len(recipients),
    )
    delivered = failed = 0
    from_email = settings.DEFAULT_FROM_EMAIL

    for subscriber in recipients:
        unsubscribe_url = f"{settings.SITE_URL.rstrip('/')}/api/emailapp/unsubscribe/{subscriber.unsubscribe_token}/"
        name = subscriber.full_name or "there"
        text_body = f"Hi {name},\n\n{summary}\n\nRead more: {url}\n\nUnsubscribe: {unsubscribe_url}"
        html_body = (
            f"<p>Hi {escape(name)},</p><p>{escape(summary)}</p>"
            f'<p><a href="{escape(url, quote=True)}">Read more</a></p>'
            f'<p><a href="{escape(unsubscribe_url, quote=True)}">Unsubscribe</a></p>'
        )
        try:
            message = EmailMultiAlternatives(
                subject=subject[:200], body=text_body, from_email=from_email,
                to=[subscriber.email],
            )
            message.attach_alternative(html_body, "text/html")
            message.send(fail_silently=False)
            delivered += 1
            EmailDelivery.objects.create(
                campaign=campaign, subscriber=subscriber,
                recipient_email=subscriber.email, status="sent", sent_at=timezone.now(),
            )
        except Exception as exc:  # delivery failures are recorded per recipient
            failed += 1
            EmailDelivery.objects.create(
                campaign=campaign, subscriber=subscriber,
                recipient_email=subscriber.email, status="failed",
                error_message=str(exc)[:2000],
            )
            logger.exception("Content notification failed for subscriber %s", subscriber.pk)

    campaign.delivered_count = delivered
    campaign.failed_count = failed
    campaign.status = "sent" if delivered else "failed"
    campaign.sent_at = timezone.now() if delivered else None
    campaign.save(update_fields=["delivered_count", "failed_count", "status", "sent_at"])
    return campaign


def queue_content_notification(**kwargs):
    """Run after the publishing transaction commits."""
    transaction.on_commit(lambda: send_content_notification(**kwargs))
