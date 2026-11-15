from django.contrib import admin
from .models import (Retailer, Product, Offer, PriceHistory, PriceAlert, MerchantAccount, Inventory, StockMovement, MarketplaceOrder, MerchantLedgerEntry, ProductChatLink, DeliveryBooking, ProductImage, RetailerBranch)

for model in (Retailer, Product, Offer, PriceHistory, PriceAlert, MerchantAccount, Inventory, StockMovement, MarketplaceOrder, MerchantLedgerEntry, ProductChatLink, DeliveryBooking, ProductImage, RetailerBranch):
    admin.site.register(model)
