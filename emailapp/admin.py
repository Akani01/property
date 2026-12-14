from django.contrib import admin
from .models import Customer, EmailSubscriber, EmailCampaign, EmailDelivery

@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "email_address", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("name", "email_address")

@admin.register(EmailSubscriber)
class EmailSubscriberAdmin(admin.ModelAdmin):
    list_display = ("email", "full_name", "is_active", "consented_at", "created_at")
    list_filter = ("is_active",)
    search_fields = ("email", "full_name")
    readonly_fields = ("unsubscribe_token", "consented_at", "created_at", "updated_at")

@admin.register(EmailCampaign)
class EmailCampaignAdmin(admin.ModelAdmin):
    list_display = ("subject", "category", "status", "recipient_count", "delivered_count", "failed_count", "created_at")
    list_filter = ("category", "status")
    search_fields = ("subject", "body_text")
    readonly_fields = ("recipient_count", "delivered_count", "failed_count", "sent_at", "created_at")

@admin.register(EmailDelivery)
class EmailDeliveryAdmin(admin.ModelAdmin):
    list_display = ("recipient_email", "campaign", "status", "sent_at", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("recipient_email", "campaign__subject", "error_message")
    readonly_fields = ("campaign", "subscriber", "recipient_email", "status", "error_message", "sent_at", "created_at")
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
