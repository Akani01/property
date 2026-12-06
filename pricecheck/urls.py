from django.urls import path
from . import views, commerce, social
app_name = 'pricecheck'
urlpatterns = [
    path('', views.home, name='home'),
    path('api/price-comparison/', views.supermarket_price_comparison, name='supermarket-price-comparison'),
    path('api/products/', views.search, name='products'),
    path('api/products/<int:pk>/offers/', views.offers, name='offers'),
    path('api/business/dashboard/', commerce.dashboard_api, name='dashboard_api'),
    path('api/business/orders/', commerce.orders_api, name='orders_api'),
    path('api/business/offers/', commerce.save_product, name='business_add_offer'),
    path('api/business/offers/<int:offer_id>/', commerce.delete_product, name='business_delete_offer'),
    path('business/', commerce.dashboard, name='dashboard'),
    path('offers/<int:offer_id>/message/', commerce.contact_seller, name='contact_seller'),
    path('offers/<int:offer_id>/checkout/', commerce.start_checkout, name='checkout'),
    path('orders/<int:pk>/', commerce.order_detail, name='order'),
    path('orders/<int:order_id>/delivery/', commerce.request_delivery, name='request_delivery'),
    path('products/<int:pk>/share/', social.product_page, name='pc_product_share'),
    path('products/<int:pk>/reviews/', social.product_reviews, name='pc_reviews'),
    path('products/<int:pk>/reviews/submit/', social.submit_review, name='pc_review_submit'),
    path('offers/<int:offer_id>/message-app/', social.message_seller_link, name='pc_message_app'),
]
