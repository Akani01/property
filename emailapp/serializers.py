from rest_framework import serializers
from .models import EmailSubscriber, EmailCampaign, EmailDelivery

class EmailSubscriberSerializer(serializers.ModelSerializer):
    consent = serializers.BooleanField(write_only=True, required=False)
    class Meta:
        model = EmailSubscriber
        fields = ["id", "email", "full_name", "categories", "is_active", "consented_at", "unsubscribed_at", "unsubscribe_token", "source", "created_at", "consent"]
        read_only_fields = ["id", "consented_at", "unsubscribed_at", "unsubscribe_token", "created_at"]
    def validate_categories(self, value):
        allowed = {x[0] for x in EmailSubscriber.CATEGORY_CHOICES}
        invalid = set(value) - allowed
        if invalid: raise serializers.ValidationError(f"Invalid categories: {', '.join(sorted(invalid))}")
        return list(dict.fromkeys(value))
    def validate(self, attrs):
        if self.instance is None and attrs.get("consent") is not True:
            raise serializers.ValidationError({"consent": "Explicit marketing consent is required."})
        if self.instance is not None and self.instance.is_active is False and attrs.get("is_active") is True and attrs.get("consent") is not True:
            raise serializers.ValidationError({"consent": "Fresh consent is required before reactivating this contact."})
        return attrs
    def create(self, validated_data):
        validated_data.pop("consent", None)
        validated_data["consented_at"] = __import__("django.utils.timezone", fromlist=["now"]).now()
        return super().create(validated_data)
    def update(self, instance, validated_data):
        consent = validated_data.pop("consent", False)
        from django.utils import timezone
        if consent:
            validated_data["consented_at"] = timezone.now()
            validated_data["unsubscribed_at"] = None
        elif validated_data.get("is_active") is False and instance.is_active:
            validated_data["unsubscribed_at"] = timezone.now()
        return super().update(instance, validated_data)

class SubscribeSerializer(serializers.Serializer):
    email = serializers.EmailField()
    full_name = serializers.CharField(max_length=160, required=False, allow_blank=True)
    categories = serializers.ListField(child=serializers.ChoiceField(choices=[c[0] for c in EmailSubscriber.CATEGORY_CHOICES]), required=False, allow_empty=True)
    consent = serializers.BooleanField()
    source = serializers.CharField(max_length=80, required=False, allow_blank=True)
    def validate_consent(self, value):
        if not value: raise serializers.ValidationError("Explicit consent is required to receive email.")
        return value

class EmailCampaignSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmailCampaign
        fields = ["id", "subject", "category", "body_text", "body_html", "status", "recipient_count", "delivered_count", "failed_count", "created_by", "created_at", "sent_at"]
        read_only_fields = ["id", "status", "recipient_count", "delivered_count", "failed_count", "created_by", "created_at", "sent_at"]
    def validate(self, attrs):
        if not (attrs.get("body_text") or getattr(self.instance, "body_text", "")):
            raise serializers.ValidationError({"body_text": "Email content is required."})
        if self.instance and self.instance.status != "draft":
            raise serializers.ValidationError("Only draft campaigns can be edited.")
        return attrs

class EmailDeliverySerializer(serializers.ModelSerializer):
    class Meta:
        model = EmailDelivery
        fields = ["id", "campaign", "recipient_email", "status", "error_message", "sent_at", "created_at"]
        read_only_fields = fields
