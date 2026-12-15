import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone


class Customer(models.Model):
    """Legacy emailapp contacts. These are NOT campaign recipients unless separately subscribed."""
    STATUS_CHOICES = (("active", "Active"), ("inactive", "Inactive"))
    name = models.CharField(max_length=200)
    email_address = models.EmailField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} <{self.email_address}>"


class EmailSubscriber(models.Model):
    CATEGORY_CHOICES = (("education", "Education"), ("properties", "Properties"), ("news", "News"), ("jobs", "Jobs"), ("general", "General updates"), ("items", "PriceCheck items"))
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=160, blank=True)
    categories = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    consented_at = models.DateTimeField(default=timezone.now)
    unsubscribed_at = models.DateTimeField(null=True, blank=True)
    unsubscribe_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    source = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["is_active", "created_at"], name="emailapp_active_created")]

    def __str__(self):
        return self.email

    def unsubscribe(self):
        self.is_active = False
        self.unsubscribed_at = timezone.now()
        self.save(update_fields=["is_active", "unsubscribed_at", "updated_at"])


class EmailCampaign(models.Model):
    CATEGORY_CHOICES = EmailSubscriber.CATEGORY_CHOICES
    STATUS_CHOICES = (("draft", "Draft"), ("sending", "Sending"), ("sent", "Sent"), ("failed", "Failed"))
    subject = models.CharField(max_length=200)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="general")
    body_text = models.TextField()
    body_html = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="draft")
    recipient_count = models.PositiveIntegerField(default=0)
    delivered_count = models.PositiveIntegerField(default=0)
    failed_count = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.subject


class EmailDelivery(models.Model):
    STATUS_CHOICES = (("sent", "Sent"), ("failed", "Failed"))
    campaign = models.ForeignKey(EmailCampaign, on_delete=models.CASCADE, related_name="deliveries")
    subscriber = models.ForeignKey(EmailSubscriber, on_delete=models.SET_NULL, null=True, blank=True, related_name="deliveries")
    recipient_email = models.EmailField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    error_message = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["campaign", "status"], name="emailapp_campaign_status"), models.Index(fields=["created_at"], name="emailapp_delivery_created")]

    def __str__(self):
        return f"{self.recipient_email} - {self.status}"
