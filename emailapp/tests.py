from django.test import TestCase
from .models import EmailSubscriber

class EmailSubscriberTests(TestCase):
    def test_unsubscribe_disables_contact(self):
        contact = EmailSubscriber.objects.create(email="test@example.com", categories=["news"])
        contact.unsubscribe(); contact.refresh_from_db()
        self.assertFalse(contact.is_active)
        self.assertIsNotNone(contact.unsubscribed_at)
