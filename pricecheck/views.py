import re
from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Case, DecimalField, F, Min, Q, When
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST
from rest_framework import serializers

from .models import (
    ExternalRetailerPrice,
    Offer,
    PriceHistory,
    Product,
    Retailer,
)


# ---------------------------------------------------------------------------
# PriceCheck category classifier
# ---------------------------------------------------------------------------
# ExternalRetailerPrice currently has no dedicated product-category column.
# We therefore classify the saved catalogue using the product title and URL.
# More specific categories are checked before the general groceries category.

CATEGORY_LABELS = {
    "groceries": "Groceries",
    "airtime": "Airtime & Data",
    "digital_vouchers": "Digital Vouchers",
    "electronics": "Electronics",
    "fashion": "Fashion",
    "home_living": "Home & Living",
    "beauty_personal_care": "Beauty & Personal Care",
    "health": "Health",
    "baby_kids": "Baby & Kids",
    "household": "Household",
    "automotive": "Automotive",
    "stationery_office": "Stationery & Office",
    "sports_outdoors": "Sports & Outdoors",
    "pets": "Pets",
    "alcohol_beverages": "Alcohol & Beverages",
    "other": "Other",
}

CATEGORY_ALIASES = {
    "all": "",
    "food": "groceries",
    "grocery": "groceries",
    "groceries": "groceries",
    "airtime_and_data": "airtime",
    "airtime_data": "airtime",
    "data": "airtime",
    "data_bundles": "airtime",
    "airtime": "airtime",
    "digital_voucher": "digital_vouchers",
    "vouchers": "digital_vouchers",
    "gift_cards": "digital_vouchers",
    "digital_vouchers": "digital_vouchers",
    "home_and_living": "home_living",
    "home_living": "home_living",
    "beauty_and_personal_care": "beauty_personal_care",
    "personal_care": "beauty_personal_care",
    "beauty": "beauty_personal_care",
    "beauty_personal_care": "beauty_personal_care",
    "baby_and_kids": "baby_kids",
    "baby_kids": "baby_kids",
    "stationery_and_office": "stationery_office",
    "stationery_office": "stationery_office",
    "sports_and_outdoors": "sports_outdoors",
    "sports_outdoors": "sports_outdoors",
    "alcohol_and_beverages": "alcohol_beverages",
    "beverages_alcohol": "alcohol_beverages",
    "alcohol_beverages": "alcohol_beverages",
}

CATEGORY_PATTERNS = [
    # Airtime/data must be tested before generic voucher terms.
    (
        "airtime",
        re.compile(
            r"\b(?:airtime|air\s*time|mobile\s+recharge|prepaid\s+data|"
            r"data\s+bundle|social\s+bundle|voice\s+bundle|"
            r"direct\s+top[\s-]?up|airtime\s+top[\s-]?up)\b",
            re.I,
        ),
    ),
    # Non-telecom digital vouchers, gift cards and gaming/app credit.
    (
        "digital_vouchers",
        re.compile(
            r"\b(?:digital\s+voucher|gift\s+card|gift\s+voucher|"
            r"1voucher|blu\s+voucher|google\s+play|roblox|"
            r"uber\s+(?:rider|eats)|prepaid\s+digital\s+voucher|"
            r"voucher\s+code|digital\s+code)\b",
            re.I,
        ),
    ),
    (
        "alcohol_beverages",
        re.compile(
            r"\b(?:beer|lager|ale|wine|champagne|prosecco|cider|"
            r"whisky|whiskey|brandy|vodka|gin|rum|tequila|liqueur|spirits)\b",
            re.I,
        ),
    ),
    (
        "baby_kids",
        re.compile(
            r"\b(?:baby|infant|nappy|nappies|diaper|diapers|baby\s+formula|"
            r"infant\s+formula|pram|stroller|cot|crib|dummy|pacifier|"
            r"baby\s+wipes|toddler)\b",
            re.I,
        ),
    ),
    (
        "pets",
        re.compile(
            r"\b(?:pet\s+food|dog\s+food|cat\s+food|dog\s+treat|cat\s+treat|"
            r"puppy|kitten|litter|bird\s+seed|pet\s+toy|pet\s+shampoo)\b",
            re.I,
        ),
    ),
    (
        "automotive",
        re.compile(
            r"\b(?:motor\s+oil|engine\s+oil|car\s+wash|car\s+care|"
            r"windscreen|windshield|tyre|tire|car\s+polish|antifreeze|"
            r"brake\s+fluid|automotive|vehicle\s+accessory)\b",
            re.I,
        ),
    ),
    (
        "stationery_office",
        re.compile(
            r"\b(?:stationery|notebook|exercise\s+book|pen\b|pencil|marker|"
            r"highlighter|printer\s+paper|copy\s+paper|stapler|folder|"
            r"office\s+suppl(?:y|ies)|school\s+suppl(?:y|ies))\b",
            re.I,
        ),
    ),
    (
        "sports_outdoors",
        re.compile(
            r"\b(?:football|soccer\s+ball|rugby\s+ball|cricket|tennis|"
            r"gym\s+equipment|dumbbell|yoga|camping|hiking|fishing|"
            r"sportswear|sports\s+equipment|bicycle|cycling)\b",
            re.I,
        ),
    ),
    (
        "beauty_personal_care",
        re.compile(
            r"\b(?:deodorant|roll[\s-]?on|antiperspirant|lotions?|lotions?\s+or\s+creams?|body\s+cream|"
            r"face\s+cream|moisturi[sz]er|skincare|skin\s+care|make[\s-]?up|"
            r"cosmetic|mascara|lipstick|foundation|perfume|fragrance|shampoo|"
            r"conditioner|hair\s+care|hair\s+colour|toothpaste|toothbrush|"
            r"body\s+wash|shower\s+gel|sanitary\s+pad|tampon|razor|shaving)\b",
            re.I,
        ),
    ),
    (
        "health",
        re.compile(
            r"\b(?:vitamin|vitamins|supplement|first\s+aid|plaster|bandage|"
            r"thermometer|blood\s+pressure|medical|health\s+care|"
            r"pain\s+relief|painkiller|antiseptic|disinfectant\s+for\s+wounds)\b",
            re.I,
        ),
    ),
    (
        "household",
        re.compile(
            r"\b(?:washing\s+powder|laundry|detergent|dishwashing|dish\s+soap|"
            r"fabric\s+softener|bleach|toilet\s+cleaner|floor\s+cleaner|"
            r"surface\s+cleaner|cleaning\s+products|refuse\s+bag|rubbish\s+bag|"
            r"bin\s+liner|kitchen\s+towel|toilet\s+paper|paper\s+towel|"
            r"sponge|scourer|air\s+freshener)\b",
            re.I,
        ),
    ),
    (
        "electronics",
        re.compile(
            r"\b(?:smartphone|mobile\s+phone|cellphone|tablet|laptop|computer|"
            r"television|tv\b|monitor|headphone|earphone|speaker|charger|"
            r"power\s+bank|usb\s+ cable|keyboard|mouse|camera|console|"
            r"playstation|xbox|nintendo|electronics|router|modem|memory\s+card)\b",
            re.I,
        ),
    ),
    (
        "fashion",
        re.compile(
            r"\b(?:t[\s-]?shirt|shirt|trouser|jeans|dress|skirt|jacket|coat|"
            r"sweater|hoodie|shorts|socks|underwear|bra\b|shoes|sneakers|"
            r"boots|sandals|handbag|wallet|belt|cap\b|hat\b|fashion|apparel)\b",
            re.I,
        ),
    ),
    (
        "home_living",
        re.compile(
            r"\b(?:sofa|couch|bed|mattress|pillow|duvet|blanket|curtain|rug|"
            r"carpet|table|chair|desk|wardrobe|cabinet|bookshelf|lamp|"
            r"homeware|home\s+decor|decorative|cookware|frying\s+pan|pot\b|"
            r"kettle|toaster|microwave|fridge|refrigerator|vacuum\s+cleaner)\b",
            re.I,
        ),
    ),
    (
        "groceries",
        re.compile(
            r"\b(?:milk|maas|yoghurt|yogurt|cheese|butter|spread|cream|eggs?|"
            r"bread|rolls|buns|flour|rice|pasta|noodles|cereal|corn\s+flakes|"
            r"oats|porridge|sugar|salt|spice|beans|baked\s+beans|tomato\s+sauce|"
            r"sauce|mayonnaise|ketchup|oil|vinegar|peanut\s+butter|jam|honey|"
            r"coffee|tea|teabags|juice|water|soft\s+drink|cooldrink|soda|"
            r"energy\s+drink|snack|chips|crisps|chocolate|sweets|biscuits|"
            r"cookies|nuts|popcorn|fruit|vegetable|potato|tomato|onion|"
            r"carrot|apple|banana|orange|grape|meat|beef|chicken|poultry|"
            r"fish|seafood|sausage|bacon|ham|frozen|ice\s+cream|pizza|"
            r"ready\s+meal|food|grocery|groceries)\b",
            re.I,
        ),
    ),
]


def normalize_category(value):
    """Convert category labels such as 'Home & Living' to canonical slugs."""
    key = re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")
    return CATEGORY_ALIASES.get(key, key)


def classify_supermarket_product(title, product_url=""):
    """Return a canonical category slug based on product title and product URL."""
    text = f"{title or ''} {product_url or ''}"

    # A network name plus a recharge/data/voice term is also an airtime item,
    # even when the scraped title omits the word 'airtime'.
    network = re.search(
        r"\b(?:mtn|vodacom|telkom|cell\s*c|rain|k['’]?nect|me\s*&\s*you)\b",
        text,
        re.I,
    )
    telecom_context = re.search(
        r"\b(?:voucher|top[\s-]?up|recharge|prepaid|data|voice|bundle)\b",
        text,
        re.I,
    )
    if network and telecom_context:
        return "airtime"

    for category, pattern in CATEGORY_PATTERNS:
        if pattern.search(text):
            return category

    # Do not silently put unknown/non-food products into Groceries.
    return "other"


# ---------------------------------------------------------------------------
# Main PriceCheck pages and merchant catalogue APIs
# ---------------------------------------------------------------------------

def home(request):
    return render(request, "pricecheck/home.html")


@require_GET
def search(request):
    q = request.GET.get("q", "").strip()[:120]
    category = request.GET.get("category", "").strip()[:80]

    products = Product.objects.all().prefetch_related("gallery_images")
    product_id = request.GET.get("id", "").strip()

    if product_id.isdecimal():
        products = products.filter(pk=int(product_id))

    if q:
        products = products.filter(
            Q(name__icontains=q)
            | Q(brand__icontains=q)
            | Q(barcode__iexact=q)
        )

    if category and category.lower() != "all":
        products = products.filter(category__iexact=category)

    products = products.annotate(
        lowest=Min("offers__price", filter=Q(offers__available=True))
    ).order_by("name")[:40]

    results = []
    for product in products:
        gallery = product.gallery_images.all()
        image = None

        if gallery.exists():
            image = request.build_absolute_uri(gallery[0].image.url)
        elif product.image_url:
            image = product.image_url

        results.append(
            {
                "id": product.id,
                "name": product.name,
                "brand": product.brand,
                "category": product.category,
                "image": image,
                "lowest": str(product.lowest) if product.lowest is not None else None,
            }
        )

    return JsonResponse({"results": results})


@require_GET
def offers(request, pk):
    entries = (
        Offer.objects.filter(
            product_id=pk,
            available=True,
            retailer__active=True,
        )
        .select_related("retailer")
        .order_by("price")[:60]
    )

    return JsonResponse(
        {
            "offers": [
                {
                    "offer_id": offer.pk,
                    "merchant_enabled": hasattr(offer.retailer, "merchant_account"),
                    "retailer": offer.retailer.name,
                    "price": str(offer.price),
                    "delivery_fee": (
                        str(offer.delivery_fee)
                        if offer.delivery_fee is not None
                        else None
                    ),
                    "url": offer.product_url,
                    "branch": offer.branch,
                    "checked_at": (
                        offer.checked_at.isoformat() if offer.checked_at else None
                    ),
                    "source": offer.source,
                }
                for offer in entries
            ]
        }
    )


@login_required
@require_POST
def business_add_offer(request):
    user = request.user
    if not (
        user.is_staff
        or user.is_superuser
        or (getattr(user, "user_type", None) == "admin" and hasattr(user, "business_profile"))
    ):
        return JsonResponse(
            {"success": False, "error": "Business account required"}, status=403
        )

    name = request.POST.get("name", "").strip()[:255]
    barcode = request.POST.get("barcode", "").strip()[:80]
    sku = request.POST.get("sku", "").strip()[:120]
    category = request.POST.get("category", "Other").strip()[:80]
    brand = request.POST.get("brand", "").strip()[:120]

    if not name or not sku:
        return JsonResponse(
            {"success": False, "error": "Product name and SKU are required"},
            status=400,
        )

    try:
        price = Decimal(request.POST.get("price", ""))
        if not price.is_finite() or price <= 0 or price > Decimal("9999999999"):
            raise InvalidOperation
    except (InvalidOperation, TypeError, ValueError):
        return JsonResponse(
            {"success": False, "error": "Enter a valid positive price"}, status=400
        )

    from hiring.models import BusinessProfile

    profile = BusinessProfile.objects.filter(user=user).first()
    if not profile and not (user.is_staff or user.is_superuser):
        return JsonResponse(
            {"success": False, "error": "Business profile required"}, status=403
        )

    store_name = profile.company_name if profile else "OppoGlobe Admin"

    with transaction.atomic():
        retailer, _ = Retailer.objects.get_or_create(
            name=store_name,
            defaults={"active": True},
        )
        product = Product.objects.filter(barcode=barcode).first() if barcode else None

        if product is None:
            product = Product.objects.filter(
                name__iexact=name,
                brand__iexact=brand,
            ).first()

        if product is None:
            product = Product.objects.create(
                name=name,
                brand=brand,
                barcode=barcode,
                sku=sku,
                category=category,
            )

        offer, _ = Offer.objects.update_or_create(
            retailer=retailer,
            retailer_sku=sku,
            branch="",
            defaults={
                "product": product,
                "price": price,
                "currency": "ZAR",
                "available": True,
                "source": "merchant",
            },
        )
        PriceHistory.objects.create(offer=offer, price=price)

    return JsonResponse(
        {
            "success": True,
            "product_id": product.pk,
            "offer_id": offer.pk,
            "message": "Offer saved",
        }
    )


class ExternalRetailerPriceSerializer(serializers.ModelSerializer):
    retailer_name = serializers.CharField(source="get_retailer_display", read_only=True)
    effective_price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        read_only=True,
    )
    source_type = serializers.SerializerMethodField()
    category = serializers.SerializerMethodField()

    class Meta:
        model = ExternalRetailerPrice
        fields = [
            "id",
            "source_type",
            "retailer",
            "retailer_name",
            "external_sku",
            "title",
            "category",
            "price",
            "promo_price",
            "effective_price",
            "product_url",
            "image_url",
            "in_stock",
            "last_synced",
        ]

    def get_source_type(self, obj):
        return "supermarket"

    def get_category(self, obj):
        return classify_supermarket_product(obj.title, obj.product_url)


# ---------------------------------------------------------------------------
# Supermarket catalogue API
# ---------------------------------------------------------------------------

@require_GET
def supermarket_price_comparison(request):
    """Search and filter all saved external retailer catalogue listings.

    Query parameters:
      q=<text>
      retailer=<retailer key>
      category=<category slug or display label>
      in_stock=true|false|all
      limit=1..100
      offset=0..N  (for Load More / pagination)
    """
    q = request.GET.get("q", "").strip()[:120]
    retailer = request.GET.get("retailer", "").strip().lower()
    requested_category_raw = request.GET.get("category", "").strip()
    requested_category = normalize_category(requested_category_raw)

    if requested_category and requested_category not in CATEGORY_LABELS:
        return JsonResponse(
            {
                "success": False,
                "error": "Unknown category.",
                "valid_categories": CATEGORY_LABELS,
            },
            status=400,
        )

    try:
        limit = int(request.GET.get("limit", 60))
    except (TypeError, ValueError):
        limit = 60
    limit = max(1, min(limit, 100))

    try:
        offset = int(request.GET.get("offset", 0))
    except (TypeError, ValueError):
        offset = 0
    offset = max(0, min(offset, 1000000))

    prices = ExternalRetailerPrice.objects.all()

    if q:
        normalized_q = re.sub(r"[^a-z0-9\s]", " ", q.lower())
        normalized_q = re.sub(r"\s+", " ", normalized_q).strip()
        prices = prices.filter(
            Q(title__icontains=q)
            | Q(normalized_key__icontains=normalized_q)
        )

    if retailer:
        valid_retailers = {
            choice[0] for choice in ExternalRetailerPrice.RETAILER_CHOICES
        }
        if retailer not in valid_retailers:
            return JsonResponse(
                {"success": False, "error": "Invalid retailer."},
                status=400,
            )
        prices = prices.filter(retailer=retailer)

    stock_filter = request.GET.get("in_stock", "true").strip().lower()
    if stock_filter in ("true", "1", "yes"):
        prices = prices.filter(in_stock=True)
    elif stock_filter in ("false", "0", "no"):
        prices = prices.filter(in_stock=False)
    elif stock_filter not in ("all", "", "any"):
        return JsonResponse(
            {"success": False, "error": "in_stock must be true, false or all."},
            status=400,
        )

    prices = prices.annotate(
        effective_price_value=Case(
            When(
                promo_price__gt=0,
                promo_price__lt=F("price"),
                then=F("promo_price"),
            ),
            default=F("price"),
            output_field=DecimalField(max_digits=10, decimal_places=2),
        )
    ).order_by("effective_price_value", "-last_synced", "id")

    results = []
    matched_before_page = 0
    has_more = False

    # Classification happens before pagination so that Airtime products cannot
    # occupy the first page of Groceries (and vice versa).
    for item in prices.iterator(chunk_size=500):
        category = classify_supermarket_product(item.title, item.product_url)
        if requested_category and category != requested_category:
            continue

        if matched_before_page < offset:
            matched_before_page += 1
            continue

        if len(results) >= limit:
            has_more = True
            break

        results.append(
            {
                "id": item.pk,
                "source_type": "supermarket",
                "retailer": item.retailer,
                "retailer_name": item.get_retailer_display(),
                "external_sku": item.external_sku,
                "title": item.title,
                "category": category,
                "category_label": CATEGORY_LABELS.get(category, "Other"),
                "price": str(item.price),
                "promo_price": (
                    str(item.promo_price)
                    if item.promo_price is not None
                    else None
                ),
                "effective_price": str(item.effective_price_value),
                "product_url": item.product_url,
                "image_url": item.image_url,
                "in_stock": item.in_stock,
                "last_synced": (
                    item.last_synced.isoformat() if item.last_synced else None
                ),
            }
        )
        matched_before_page += 1

    next_offset = offset + len(results) if has_more else None

    return JsonResponse(
        {
            "success": True,
            "count": len(results),
            "limit": limit,
            "offset": offset,
            "has_more": has_more,
            "next_offset": next_offset,
            "category": requested_category or "all",
            "results": results,
        }
    )
