from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import SubscribeView, UnsubscribeView, EmailSubscriberViewSet, EmailCampaignViewSet, EmailDeliveryViewSet

router = DefaultRouter()
router.register("subscribers", EmailSubscriberViewSet, basename="email-subscriber")
router.register("campaigns", EmailCampaignViewSet, basename="email-campaign")
router.register("deliveries", EmailDeliveryViewSet, basename="email-delivery")
urlpatterns = [path("subscribe/", SubscribeView.as_view(), name="email-subscribe"), path("unsubscribe/<uuid:token>/", UnsubscribeView.as_view(), name="email-unsubscribe"), path("", include(router.urls))]
