from rest_framework import serializers
from .models import ExternalRetailerPrice


class ExternalRetailerPriceSerializer(serializers.ModelSerializer):
    retailer_name = serializers.CharField(source='get_retailer_display', read_only=True)
    effective_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    source_type = serializers.SerializerMethodField()

    class Meta:
        model = ExternalRetailerPrice
        fields = [
            'id',
            'source_type',
            'retailer',
            'retailer_name',
            'external_sku',
            'title',
            'price',
            'promo_price',
            'effective_price',
            'product_url',
            'image_url',
            'in_stock',
            'last_synced',
        ]

    def get_source_type(self, obj):
        return 'supermarket'
