from django.test import TestCase, override_settings
from django.core import mail
from rest_framework.test import APIClient
from .models import EmailSubscriber, EmailCampaign, EmailDelivery
from .notifications import send_content_notification


class EmailSubscriberTests(TestCase):
    def test_unsubscribe_disables_contact(self):
        contact = EmailSubscriber.objects.create(email="test@example.com", categories=["news"])
        contact.unsubscribe()
        contact.refresh_from_db()
        self.assertFalse(contact.is_active)
        self.assertIsNotNone(contact.unsubscribed_at)

    def test_homepage_subscription_is_saved_to_email_studio_audience(self):
        response = APIClient().post(
            "/api/emailapp/subscribe/",
            {"email": "homepage@example.com", "categories": ["education", "items"],
             "consent": True, "source": "homepage"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        contact = EmailSubscriber.objects.get(email="homepage@example.com")
        self.assertTrue(contact.is_active)
        self.assertEqual(contact.categories, ["education", "items"])
        self.assertEqual(contact.source, "homepage")

    def test_subscription_requires_explicit_consent(self):
        response = APIClient().post(
            "/api/emailapp/subscribe/",
            {"email": "no-consent@example.com", "categories": ["news"], "consent": False},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(EmailSubscriber.objects.filter(email="no-consent@example.com").exists())

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", DEFAULT_FROM_EMAIL="OppoGlobe <test@example.com>", SITE_URL="https://oppoglobe.co.za")
    def test_published_content_notification_is_logged_and_sent(self):
        EmailSubscriber.objects.create(email="reader@example.com", categories=["education"])
        campaign = send_content_notification(
            category="education", subject="New learning resource",
            summary="A new study resource is available.",
            url="https://oppoglobe.co.za/education/",
        )
        self.assertIsNotNone(campaign)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(campaign.status, "sent")
        self.assertEqual(campaign.delivered_count, 1)
        self.assertEqual(EmailDelivery.objects.filter(status="sent").count(), 1)
