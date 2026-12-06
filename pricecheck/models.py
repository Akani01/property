from django.db import models
from django.conf import settings
from django.utils import timezone

class Retailer(models.Model):
    name = models.CharField(max_length=160, unique=True)
    website = models.URLField(blank=True)
    logo = models.URLField(blank=True)
    active = models.BooleanField(default=True)
    def __str__(self): return self.name

class Product(models.Model):
    name = models.CharField(max_length=255)
    brand = models.CharField(max_length=120, blank=True)
    barcode = models.CharField(max_length=80, blank=True, db_index=True)
    sku = models.CharField(max_length=120, blank=True)
    category = models.CharField(max_length=80, default='Other', db_index=True)
    image_url = models.URLField(blank=True)
    def __str__(self): return self.name

class RetailerBranch(models.Model):
    retailer = models.ForeignKey(Retailer, on_delete=models.CASCADE, related_name='locations')
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=300, blank=True)
    latitude = models.DecimalField(max_digits=10, decimal_places=7)
    longitude = models.DecimalField(max_digits=10, decimal_places=7)
    active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['retailer','name'], name='pricecheck_branch_unique')]

class Offer(models.Model):
    retailer = models.ForeignKey(Retailer, on_delete=models.CASCADE, related_name='offers')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='offers')
    retailer_sku = models.CharField(max_length=160)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default='ZAR')
    product_url = models.URLField(blank=True)
    available = models.BooleanField(default=True)
    branch = models.CharField(max_length=200, blank=True)
    branch_location = models.ForeignKey(RetailerBranch, on_delete=models.SET_NULL, null=True, blank=True, related_name="offers")
    source = models.CharField(max_length=30, default='merchant')
    checked_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['retailer','retailer_sku','branch'], name='pricecheck_unique_offer')]
    def __str__(self): return f'{self.product} - {self.retailer}'

class PriceHistory(models.Model):
    offer = models.ForeignKey(Offer, on_delete=models.CASCADE, related_name='history')
    price = models.DecimalField(max_digits=12, decimal_places=2)
    recorded_at = models.DateTimeField(auto_now_add=True)

class PriceAlert(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    target_price = models.DecimalField(max_digits=12, decimal_places=2)
    active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['user','product'], name='pricecheck_unique_alert')]


# PriceCheck Pro: existing Retailer, Product and Offer records are retained.
class MerchantAccount(models.Model):
    retailer = models.OneToOneField(Retailer, on_delete=models.CASCADE, related_name='merchant_account')
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='pricecheck_merchants')
    business_profile = models.ForeignKey('hiring.BusinessProfile', on_delete=models.PROTECT, related_name='pricecheck_accounts')
    created_at = models.DateTimeField(auto_now_add=True)

class Inventory(models.Model):
    offer = models.OneToOneField(Offer, on_delete=models.CASCADE, related_name='inventory')
    on_hand = models.PositiveIntegerField(default=0)
    reserved = models.PositiveIntegerField(default=0)
    cost_per_unit = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)
    @property
    def available(self): return max(0, self.on_hand-self.reserved)

class StockMovement(models.Model):
    inventory = models.ForeignKey(Inventory, on_delete=models.PROTECT, related_name='movements')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    delta = models.IntegerField()
    reason = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

class MarketplaceOrder(models.Model):
    STATUS = [(x,x) for x in ('pending_payment','paid','preparing','ready','dispatched','delivered','completed','cancelled','refunded')]
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='pricecheck_orders')
    merchant = models.ForeignKey(MerchantAccount,on_delete=models.PROTECT,related_name='orders')
    offer = models.ForeignKey(Offer,on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=12,decimal_places=2)
    delivery_fee = models.DecimalField(max_digits=12,decimal_places=2,default=0)
    total = models.DecimalField(max_digits=12,decimal_places=2)
    status = models.CharField(max_length=30,choices=STATUS,default='pending_payment')
    payment_gateway = models.CharField(max_length=30,default='yoco')
    checkout_reference = models.CharField(max_length=180,blank=True,db_index=True)
    payment_reference = models.CharField(max_length=180,blank=True)
    payment_verified_at = models.DateTimeField(null=True,blank=True)
    delivery_method = models.CharField(max_length=20,choices=[('collection','Collection'),('seller','Seller delivery'),('courier','Courier')],default='collection')
    delivery_address = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

class MerchantLedgerEntry(models.Model):
    merchant = models.ForeignKey(MerchantAccount,on_delete=models.PROTECT,related_name='ledger')
    order = models.ForeignKey(MarketplaceOrder,on_delete=models.PROTECT,null=True,blank=True)
    kind = models.CharField(max_length=24,choices=[(x,x) for x in ('sale','commission','refund','payout','adjustment')])
    amount = models.DecimalField(max_digits=12,decimal_places=2)
    reference = models.CharField(max_length=200,unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

class ProductChatLink(models.Model):
    offer = models.ForeignKey(Offer,on_delete=models.CASCADE)
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    conversation = models.ForeignKey('hiring.Conversation',on_delete=models.CASCADE)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['offer','buyer'],name='pricecheck_unique_product_chat')]

class DeliveryBooking(models.Model):
    order = models.OneToOneField(MarketplaceOrder,on_delete=models.PROTECT,related_name='delivery')
    courier = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,blank=True)
    status = models.CharField(max_length=20,default='requested')
    pickup_address = models.TextField()
    dropoff_address = models.TextField()
    location_sharing = models.BooleanField(default=False)
    latitude = models.DecimalField(max_digits=10,decimal_places=7,null=True,blank=True)
    longitude = models.DecimalField(max_digits=10,decimal_places=7,null=True,blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='gallery_images')
    image = models.ImageField(upload_to='pricecheck/products/%Y/%m/%d/')
    position = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['position', 'id']

class ExternalRetailerPrice(models.Model):
    RETAILER_CHOICES = [
        ('shoprite', 'Shoprite'),
        ('spar', 'SPAR'),
        ('checkers', 'Checkers'),
        ('pnp', 'Pick n Pay'),
        ('woolworths', 'Woolworths'),
    ]

    retailer = models.CharField(max_length=32, choices=RETAILER_CHOICES, db_index=True)
    external_sku = models.CharField(max_length=128, db_index=True)
    title = models.CharField(max_length=255)
    normalized_key = models.CharField(max_length=255, db_index=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    promo_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    product_url = models.URLField(max_length=500)
    image_url = models.URLField(max_length=500, blank=True)
    in_stock = models.BooleanField(default=True)
    last_synced = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('retailer', 'external_sku')
        ordering = ['price']
        indexes = [
            models.Index(fields=['normalized_key', 'price']),
            models.Index(fields=['retailer', 'last_synced']),
        ]

    def __str__(self):
        return f"{self.get_retailer_display()} - {self.title} (R{self.effective_price})"

    @property
    def effective_price(self):
        return self.promo_price if self.promo_price is not None else self.price