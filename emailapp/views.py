import logging
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.utils import timezone
from django.shortcuts import render
from django.contrib.auth.decorators import login_required, user_passes_test
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import EmailSubscriber, EmailCampaign, EmailDelivery
from .serializers import EmailSubscriberSerializer, SubscribeSerializer, EmailCampaignSerializer, EmailDeliverySerializer

logger = logging.getLogger(__name__)

class SubscribeView(APIView):
    permission_classes = [permissions.AllowAny]
    def post(self, request):
        serializer = SubscribeSerializer(data=request.data); serializer.is_valid(raise_exception=True); data = serializer.validated_data
        subscriber, created = EmailSubscriber.objects.update_or_create(email=data["email"].lower(), defaults={"full_name": data.get("full_name", ""), "categories": data.get("categories") or ["general"], "is_active": True, "unsubscribed_at": None, "source": data.get("source", ""), "consented_at": timezone.now()})
        return Response({"status":"success", "message":"Subscription saved." if created else "Your subscription preferences were updated.", "data":{"email":subscriber.email,"categories":subscriber.categories,"is_active":subscriber.is_active}}, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

class UnsubscribeView(APIView):
    permission_classes = [permissions.AllowAny]
    def get(self, request, token): return self._unsubscribe(token)
    def post(self, request, token): return self._unsubscribe(token)
    def _unsubscribe(self, token):
        try: subscriber = EmailSubscriber.objects.get(unsubscribe_token=token, is_active=True)
        except (EmailSubscriber.DoesNotExist, ValueError): return Response({"status":"error","message":"Subscription not found or already inactive."}, status=status.HTTP_404_NOT_FOUND)
        subscriber.unsubscribe(); return Response({"status":"success","message":"You have been unsubscribed."})

class EmailSubscriberViewSet(viewsets.ModelViewSet):
    serializer_class = EmailSubscriberSerializer
    permission_classes = [permissions.IsAdminUser]
    queryset = EmailSubscriber.objects.all()
    def get_queryset(self):
        qs = super().get_queryset(); active = self.request.query_params.get("active"); category = self.request.query_params.get("category")
        if active in ("true", "false"): qs = qs.filter(is_active=(active == "true"))
        if category:
            matching_ids = [s.pk for s in qs if category in (s.categories or []) or "general" in (s.categories or [])]
            qs = qs.filter(pk__in=matching_ids)
        return qs

class EmailDeliveryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = EmailDeliverySerializer; permission_classes = [permissions.IsAdminUser]
    queryset = EmailDelivery.objects.select_related("campaign", "subscriber").all()
    def get_queryset(self):
        qs = super().get_queryset(); campaign_id = self.request.query_params.get("campaign"); delivery_status = self.request.query_params.get("status")
        if campaign_id: qs = qs.filter(campaign_id=campaign_id)
        if delivery_status in ("sent", "failed"): qs = qs.filter(status=delivery_status)
        return qs

def eligible_subscribers(category):
    active = EmailSubscriber.objects.filter(is_active=True).only("id", "email", "full_name", "categories", "unsubscribe_token")
    return [s for s in active if category in (s.categories or []) or "general" in (s.categories or [])]

class EmailCampaignViewSet(viewsets.ModelViewSet):
    serializer_class = EmailCampaignSerializer; permission_classes = [permissions.IsAdminUser]
    queryset = EmailCampaign.objects.select_related("created_by").all()
    def perform_create(self, serializer): serializer.save(created_by=self.request.user)
    @action(detail=False, methods=["post"])
    def preview(self, request):
        category = request.data.get("category", "general"); allowed = {v for v, _ in EmailSubscriber.CATEGORY_CHOICES}
        if category not in allowed: return Response({"status":"error","message":"Choose a valid audience category."}, status=status.HTTP_400_BAD_REQUEST)
        recipients = eligible_subscribers(category)
        return Response({"status":"success","data":{"category":category,"recipient_count":len(recipients),"sample_recipients":[{"email":s.email,"name":s.full_name} for s in recipients[:5]]}})
    @action(detail=True, methods=["post"])
    def send(self, request, pk=None):
        campaign = self.get_object()
        if campaign.status != "draft": return Response({"status":"error","message":"Only draft campaigns can be sent."}, status=status.HTTP_409_CONFLICT)
        if request.data.get("confirm") is not True: return Response({"status":"error","message":"Explicit confirmation is required before sending."}, status=status.HTTP_400_BAD_REQUEST)
        recipients = eligible_subscribers(campaign.category)
        if not recipients: return Response({"status":"error","message":"There are no active subscribers for this category."}, status=status.HTTP_400_BAD_REQUEST)
        claimed = EmailCampaign.objects.filter(pk=campaign.pk, status="draft").update(status="sending", recipient_count=len(recipients))
        if claimed != 1: return Response({"status":"error","message":"This campaign has already been claimed for sending."}, status=status.HTTP_409_CONFLICT)
        campaign.refresh_from_db(); delivered = failed = 0; from_email = settings.DEFAULT_FROM_EMAIL
        for subscriber in recipients:
            # Never build public email links from the incoming request host:
            # reverse proxies can expose an internal host such as 127.0.0.1.
            # SITE_URL must be the externally reachable production domain.
            public_site_url = settings.SITE_URL.rstrip("/")
            unsubscribe_url = f"{public_site_url}/api/emailapp/unsubscribe/{subscriber.unsubscribe_token}/"
            name = subscriber.full_name or "there"
            text_body = campaign.body_text.replace("{{name}}", name) + f"\n\nUnsubscribe: {unsubscribe_url}"
            try:
                message = EmailMultiAlternatives(subject=campaign.subject, body=text_body, from_email=from_email, to=[subscriber.email])
                if campaign.body_html:
                    html_body = campaign.body_html.replace("{{name}}", name) + f'<p><a href="{unsubscribe_url}">Unsubscribe</a></p>'
                    message.attach_alternative(html_body, "text/html")
                message.send(fail_silently=False); delivered += 1
                EmailDelivery.objects.create(campaign=campaign, subscriber=subscriber, recipient_email=subscriber.email, status="sent", sent_at=timezone.now())
            except Exception as exc:
                failed += 1; EmailDelivery.objects.create(campaign=campaign, subscriber=subscriber, recipient_email=subscriber.email, status="failed", error_message=str(exc)[:2000]); logger.exception("Email send failed for subscriber id=%s", subscriber.pk)
        campaign.delivered_count = delivered; campaign.failed_count = failed; campaign.status = "sent" if delivered else "failed"; campaign.sent_at = timezone.now() if delivered else None
        campaign.save(update_fields=["delivered_count", "failed_count", "status", "sent_at"])
        return Response({"status":"success" if delivered else "error","message":"Campaign processing completed.","data":{"recipients":len(recipients),"delivered":delivered,"failed":failed,"campaign":self.get_serializer(campaign).data}}, status=status.HTTP_200_OK if delivered else status.HTTP_502_BAD_GATEWAY)
    @action(detail=False, methods=["get"])
    def stats(self, request):
        subs = EmailSubscriber.objects.all(); campaigns = EmailCampaign.objects.all()
        return Response({"status":"success","data":{"subscribers_total":subs.count(),"subscribers_active":subs.filter(is_active=True).count(),"subscribers_unsubscribed":subs.filter(is_active=False).count(),"campaigns_total":campaigns.count(),"campaigns_sent":campaigns.filter(status="sent").count(),"campaigns_failed":campaigns.filter(status="failed").count(),"deliveries_sent":EmailDelivery.objects.filter(status="sent").count(),"deliveries_failed":EmailDelivery.objects.filter(status="failed").count(),"by_category":{cat:sum(1 for s in subs.filter(is_active=True) if cat in (s.categories or []) or "general" in (s.categories or [])) for cat,_ in EmailSubscriber.CATEGORY_CHOICES}}})

@login_required
@user_passes_test(lambda user: user.is_staff)
def email_studio_page(request): return render(request, "emailapp/email_studio.html")
