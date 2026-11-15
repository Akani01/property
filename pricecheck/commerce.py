from decimal import Decimal, InvalidOperation
from uuid import uuid4
from django.db import IntegrityError
from django.core.files.images import get_image_dimensions
from .models import ProductImage
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.core.exceptions import ValidationError
from django.db.models import Sum, F, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST, require_GET, require_http_methods
from hiring.models import BusinessProfile, Conversation, Message, MessageRecipient
from .models import Retailer, Product, Offer, PriceHistory, MerchantAccount, Inventory, StockMovement, MarketplaceOrder, MerchantLedgerEntry, ProductChatLink, DeliveryBooking


def merchant_for(user):
    """Create an account for an unclaimed business; never take over an existing retailer."""
    profile = BusinessProfile.objects.filter(user=user).first()
    if profile is None:
        return None
    existing = MerchantAccount.objects.select_related('retailer').filter(business_profile=profile).first()
    if existing:
        return existing if existing.owner_id == user.pk else None
    company_name = (profile.company_name or '').strip()
    if not company_name:
        return None
    # Serialize registration for this business profile and avoid partial retailer creation.
    with transaction.atomic():
        profile = BusinessProfile.objects.select_for_update().get(pk=profile.pk)
        existing = MerchantAccount.objects.filter(business_profile=profile).first()
        if existing:
            return existing if existing.owner_id == user.pk else None
        if Retailer.objects.filter(name=company_name).exists():
            return None  # Legacy retailer requires an explicit verified ownership link.
        retailer = Retailer.objects.create(name=company_name, active=True)
        return MerchantAccount.objects.create(
            retailer=retailer, owner=user, business_profile=profile
        )

class ProductSaveError(Exception):
    def __init__(self, payload, status):
        self.payload = payload
        self.status = status

@login_required
@require_POST
def save_product(request):
    try:
        return _save_product_impl(request)
    except ProductSaveError as exc:
        return JsonResponse(exc.payload, status=exc.status)

@login_required
@require_POST
def _save_product_impl(request):
    name = request.POST.get('name','').strip()[:255]
    sku = request.POST.get('sku','').strip()[:120]
    if not name:
        return JsonResponse({'success':False,'error':'Product name is required'}, status=400)
    try:
        price = Decimal(request.POST.get('price',''))
        cost = Decimal(request.POST.get('cost') or '0')
        stock = int(request.POST.get('stock',''))
        if not price.is_finite() or not cost.is_finite() or price<=0 or cost<0 or stock<0:
            raise ValueError()
    except (ValueError, InvalidOperation, TypeError):
        return JsonResponse({'success':False,'error':'Valid price and stock are required'}, status=400)
    images = request.FILES.getlist('images')
    if len(images)>10:
        return JsonResponse({'success':False,'error':'Maximum 10 product images'}, status=400)
    for uploaded in images:
        if uploaded.size>8*1024*1024 or uploaded.size==0:
            return JsonResponse({'success':False,'error':'Each image must be under 8 MB'}, status=400)
        if uploaded.content_type not in ('image/jpeg','image/png','image/webp'):
            return JsonResponse({'success':False,'error':'Only JPG, PNG or WebP images are supported'}, status=400)
        try:
            w,h=get_image_dimensions(uploaded)
            uploaded.seek(0)
            if not w or not h: raise ValueError()
        except (ValueError, OSError, ValidationError):
            return JsonResponse({'success':False,'error':'An uploaded image is invalid'}, status=400)
    try:
        offer_id = int(request.POST.get('offer_id') or 0)
    except ValueError:
        return JsonResponse({'success':False,'error':'Invalid offer ID'},status=400)
    # Keep storage clean if a later database operation fails.
    saved_files = []
    try:
      with transaction.atomic():
          merchant=merchant_for(request.user)
          if not merchant:
              raise ProductSaveError({'success':False,'error':'A business profile is required, or this retailer name already belongs to an account. Contact support to verify ownership'}, 403)
          if offer_id:
              offer=Offer.objects.select_for_update().filter(pk=offer_id,retailer=merchant.retailer).first()
              if offer is None:
                  raise ProductSaveError({'success':False,'error':'Product not found in your business'}, 404)
              product=offer.product
          else:
              if not sku: sku='OG-' + uuid4().hex[:12].upper()
              offer=Offer.objects.select_for_update().filter(retailer=merchant.retailer,retailer_sku=sku,branch='').first()
              if offer:
                  product=offer.product
              else:
                  product=Product.objects.create(name=name,sku=sku)
                  offer=Offer(retailer=merchant.retailer,retailer_sku=sku,branch='',product=product)
          if Offer.objects.filter(product=product).exclude(retailer=merchant.retailer).exists():
              raise ProductSaveError({'success':False,'error':'This product is shared with other retailers and cannot be edited here'},409)
          if offer.pk and sku and sku != offer.retailer_sku:
              if Offer.objects.filter(retailer=merchant.retailer,retailer_sku=sku,branch='').exclude(pk=offer.pk).exists():
                  raise ProductSaveError({'success':False,'error':'SKU already belongs to another product'},409)
              offer.retailer_sku=sku
          product.name=name
          product.brand=request.POST.get('brand','').strip()[:120]
          product.barcode=request.POST.get('barcode','').strip()[:80]
          product.sku=sku or product.sku
          product.category=request.POST.get('category','Other').strip()[:80] or 'Other'
          product.save()
          offer.price=price;offer.currency='ZAR';offer.source='merchant';offer.available=True;offer.save()
          inv,_=Inventory.objects.select_for_update().get_or_create(offer=offer)
          if stock<inv.reserved:
              raise ProductSaveError({'success':False,'error':'Stock cannot be less than reserved units'}, 409)
          delta=stock-inv.on_hand
          inv.on_hand=stock;inv.cost_per_unit=cost;inv.save()
          if delta:
              StockMovement.objects.create(inventory=inv,actor=request.user,delta=delta,reason='Merchant stock update')
          PriceHistory.objects.create(offer=offer,price=price)
          existing=list(product.gallery_images.all())
          owner_offer_count=Offer.objects.filter(product=product).exclude(retailer=merchant.retailer).exists()
          if owner_offer_count and (images or request.POST.getlist('delete_image_ids')):
              raise ProductSaveError({'success':False,'error':'This shared product gallery cannot be edited; contact support'}, 409)
          delete_ids=set(request.POST.getlist('delete_image_ids'))
          if any(not v.isdigit() for v in delete_ids) or not delete_ids.issubset({str(im.pk) for im in existing}):
              raise ProductSaveError({'success':False,'error':'Invalid gallery image selection'},400)
          for item in existing:
              if str(item.pk) in delete_ids: item.delete()
          new_items=[]
          for uploaded in images:
              image_obj = ProductImage.objects.create(product=product,image=uploaded,position=0)
              saved_files.append((image_obj.image.storage, image_obj.image.name))
              new_items.append(image_obj)
          all_items=list(product.gallery_images.all())
          ordered_ids=request.POST.getlist('image_order')
          ids_by_order=[]
          for value in ordered_ids:
              if value.isdigit() and any(x.pk==int(value) for x in all_items):
                  ids_by_order.append(int(value))
          for item in all_items:
              if item.pk not in ids_by_order and item.pk not in {x.pk for x in new_items}: ids_by_order.append(item.pk)
          new_idx=request.POST.get('main_new_index','')
          try: new_idx=int(new_idx)
          except ValueError: new_idx=-1
          if 0<=new_idx<len(new_items):
              selected = new_items[new_idx].pk
              if selected in ids_by_order: ids_by_order.remove(selected)
              ids_by_order.insert(0,selected)
          ids_by_order.extend(x.pk for x in new_items if x.pk not in ids_by_order)
          main_id=request.POST.get('main_image_id','')
          if main_id.isdigit() and int(main_id) in ids_by_order:
              ids_by_order.remove(int(main_id));ids_by_order.insert(0,int(main_id))
          if len(set(ids_by_order)) != len(ids_by_order):
              raise ProductSaveError({'success':False,'error':'Duplicate gallery image ordering'},400)
          if len(ids_by_order)>10:
              raise ProductSaveError({'success':False,'error':'Maximum 10 product images'}, 400)
          if not ids_by_order and (request.POST.get('remove_image') == '1' or not product.image_url):
              raise ProductSaveError({'success':False,'error':'Upload at least one product image'}, 400)
          for index,pk in enumerate(ids_by_order): ProductImage.objects.filter(pk=pk,product=product).update(position=index)
          if request.POST.get('remove_image')=='1': product.image_url='';product.save(update_fields=['image_url'])
    except Exception:
        # Database transactions do not undo files written to media storage.
        for storage, name in saved_files:
            try: storage.delete(name)
            except Exception: pass
        raise
    return JsonResponse({'success':True,'offer_id':offer.pk,'product_id':product.pk,'available':inv.available,'message':'Product and gallery saved'})


@login_required
@require_http_methods(['DELETE'])
def delete_product(request, offer_id):
    with transaction.atomic():
        merchant = MerchantAccount.objects.filter(owner=request.user).first()
        if merchant is None:
            return JsonResponse({'success':False,'error':'Merchant account required'},status=403)
        offer = Offer.objects.select_for_update().filter(pk=offer_id,retailer=merchant.retailer).first()
        if offer is None:
            return JsonResponse({'success':False,'error':'Product not found'},status=404)
        if MarketplaceOrder.objects.filter(offer=offer).exclude(status__in=['cancelled','refunded','completed']).exists():
            return JsonResponse({'success':False,'error':'Product has active orders and cannot be removed'},status=409)
        offer.available = False
        offer.save(update_fields=['available','checked_at'])
    return JsonResponse({'success':True,'message':'Product removed from public listings. Historical records retained.'})


@login_required
@require_GET
def dashboard_api(request):
    merchant=MerchantAccount.objects.filter(owner=request.user).select_related('retailer').first()
    if merchant is None: merchant=merchant_for(request.user)
    if merchant is None:
        return JsonResponse({'success':False,'error':'A business profile is required'},status=403)
    inventories=Inventory.objects.filter(offer__retailer=merchant.retailer,offer__available=True).select_related('offer__product').prefetch_related('offer__product__gallery_images')
    items=[]
    for inv in inventories:
        offer=inv.offer;product=offer.product
        gallery=[{'id':im.pk,'url':request.build_absolute_uri(im.image.url),'position':im.position} for im in product.gallery_images.all()]
        items.append({'offer_id':offer.pk,'id':offer.pk,'product_id':product.pk,'name':product.name,'product':product.name,'brand':product.brand,'barcode':product.barcode,'sku':offer.retailer_sku,'category':product.category,'price':str(offer.price),'cost':str(inv.cost_per_unit),'stock':inv.on_hand,'on_hand':inv.on_hand,'reserved':inv.reserved,'available':inv.available,'legacy_image':product.image_url,'image':gallery[0]['url'] if gallery else product.image_url,'images':gallery})
    orders=list(MarketplaceOrder.objects.filter(merchant=merchant).order_by('-created_at')[:30].values('id','status','quantity','total','created_at'))
    for order in orders: order['total']=str(order['total']);order['created_at']=order['created_at'].isoformat()
    return JsonResponse({'success':True,'merchant':merchant.retailer.name,'business':merchant.retailer.name,'products':items,'inventory':items,'orders':orders,'stock_value':str(sum((i.on_hand*i.cost_per_unit for i in inventories),Decimal('0'))),'ledger_balance':str(MerchantLedgerEntry.objects.filter(merchant=merchant).aggregate(total=Sum('amount'))['total'] or 0)})


@login_required
@require_GET
def orders_api(request):
    qs=MarketplaceOrder.objects.filter(buyer=request.user).select_related('offer__product').order_by('-created_at')[:50]
    return JsonResponse({'success':True,'orders':[{'id':o.pk,'product':o.offer.product.name,'quantity':o.quantity,'unit_price':str(o.unit_price),'delivery_method':o.delivery_method,'total':str(o.total),'status':o.status,'created_at':o.created_at.isoformat()} for o in qs]})

@login_required
@require_GET
def dashboard(request):
    merchant=MerchantAccount.objects.filter(owner=request.user).first()
    if not merchant:
        merchant=merchant_for(request.user)
    if not merchant: return render(request,'pricecheck/dashboard.html',{'merchant':None})
    inventory=Inventory.objects.filter(offer__retailer=merchant.retailer).select_related('offer__product')
    stock_value=sum((x.on_hand*x.cost_per_unit for x in inventory),Decimal('0'))
    sales=MerchantLedgerEntry.objects.filter(merchant=merchant).aggregate(total=Sum('amount'))['total'] or Decimal('0')
    return render(request,'pricecheck/dashboard.html',{'merchant':merchant,'inventory':inventory,'stock_value':stock_value,'ledger_balance':sales,'orders':MarketplaceOrder.objects.filter(merchant=merchant).order_by('-created_at')[:30]})

@login_required
@require_POST
def contact_seller(request,offer_id):
    offer=get_object_or_404(Offer.objects.select_related('retailer'),pk=offer_id)
    merchant=get_object_or_404(MerchantAccount,retailer=offer.retailer)
    if merchant.owner_id==request.user.pk: return JsonResponse({'error':'Cannot message yourself'},status=400)
    body=request.POST.get('message','').strip()[:3000]
    if not body: return JsonResponse({'error':'Message required'},status=400)
    with transaction.atomic():
        link=ProductChatLink.objects.select_for_update().filter(offer=offer,buyer=request.user).first()
        if not link:
            conversation=Conversation.objects.create()
            conversation.participants.add(request.user,merchant.owner)
            link=ProductChatLink.objects.create(offer=offer,buyer=request.user,conversation=conversation)
        msg=Message.objects.create(conversation=link.conversation,sender=request.user,content=f'[Product: {offer.product.name} / Offer #{offer.pk}]\n{body}')
        MessageRecipient.objects.create(message=msg,recipient=merchant.owner)
        link.conversation.save(update_fields=['updated_at'])
    return JsonResponse({'success':True,'conversation_id':str(link.conversation_id)})

@login_required
@require_POST
def start_checkout(request,offer_id):
    try: quantity=int(request.POST.get('quantity','1'))
    except ValueError: return JsonResponse({'error':'Invalid quantity'},status=400)
    if quantity<1 or quantity>1000: return JsonResponse({'error':'Invalid quantity'},status=400)
    method=request.POST.get('delivery_method','collection')
    if method not in ('collection','seller','courier'): return JsonResponse({'error':'Invalid delivery method'},status=400)
    with transaction.atomic():
        offer=get_object_or_404(Offer.objects.select_related('retailer'),pk=offer_id,available=True,retailer__active=True)
        merchant=get_object_or_404(MerchantAccount,retailer=offer.retailer)
        if merchant.owner_id==request.user.pk: return JsonResponse({'error':'Cannot buy own product'},status=400)
        inv=get_object_or_404(Inventory.objects.select_for_update(),offer=offer)
        if inv.available<quantity: return JsonResponse({'error':'Insufficient stock'},status=409)
        if method=='courier': return JsonResponse({'error':'Courier quoting and booking not yet enabled; select collection'},status=409)
        if method=='seller' and offer.delivery_fee is None: return JsonResponse({'error':'Seller delivery not offered'},status=409)
        if offer.currency != 'ZAR': return JsonResponse({'error':'Only ZAR checkout is currently supported'},status=409)
        fee=offer.delivery_fee if method=='seller' else Decimal('0')
        if method!='collection' and not request.POST.get('delivery_address','').strip(): return JsonResponse({'error':'Delivery address required'},status=400)
        order=MarketplaceOrder.objects.create(buyer=request.user,merchant=merchant,offer=offer,quantity=quantity,unit_price=offer.price,delivery_fee=fee,total=offer.price*quantity+fee,delivery_method=method,delivery_address=request.POST.get('delivery_address','').strip()[:1000])
        inv.reserved+=quantity; inv.save(update_fields=['reserved','updated_at'])
    try:
        from carwash.payments.registry import get_gateway
        gateway=get_gateway('yoco')
        success=request.build_absolute_uri(reverse('pricecheck:order',args=[order.pk]))
        cancel=request.build_absolute_uri(reverse('pricecheck:order',args=[order.pk]))
        result=gateway.create_checkout(amount=order.total,reference=f'PRICECHECK-{order.pk}',success_url=success,cancel_url=cancel,metadata={'pricecheck_order_id':str(order.pk)},currency='ZAR',idempotency_key=f'pricecheck-{order.pk}')
        if not result.get('success',True): raise RuntimeError(result.get('error','Checkout failed'))
        redirect_url=result.get('redirect_url')
        if not redirect_url: raise RuntimeError('Gateway returned no redirect URL')
        order.checkout_reference=str(result.get('checkout_id','')); order.save(update_fields=['checkout_reference'])
        return JsonResponse({'success':True,'redirect_url':redirect_url,'order_id':order.pk})
    except Exception:
        # No payment was verified. Release reservation, never create ledger earnings.
        with transaction.atomic():
            locked=MarketplaceOrder.objects.select_for_update().get(pk=order.pk)
            if locked.status=='pending_payment':
                inv=Inventory.objects.select_for_update().get(offer=locked.offer)
                inv.reserved=max(0,inv.reserved-locked.quantity); inv.save(update_fields=['reserved','updated_at'])
                locked.status='cancelled'; locked.save(update_fields=['status'])
        return JsonResponse({'error':'Checkout unavailable. No payment was confirmed; please retry later.'},status=503)

@login_required
@require_GET
def order_detail(request,pk):
    order=get_object_or_404(MarketplaceOrder.objects.select_related('offer__product','merchant'),pk=pk)
    if request.user.pk not in (order.buyer_id,order.merchant.owner_id) and not request.user.is_staff:
        return JsonResponse({'error':'Forbidden'},status=403)
    return render(request,'pricecheck/order.html',{'order':order})

@login_required
@require_POST
def request_delivery(request,order_id):
    order=get_object_or_404(MarketplaceOrder,pk=order_id,merchant__owner=request.user)
    if order.status not in ('paid','preparing','ready'): return JsonResponse({'error':'Order not eligible for delivery'},status=409)
    if order.delivery_method=='collection': return JsonResponse({'error':'Collection order'},status=409)
    booking,created=DeliveryBooking.objects.get_or_create(order=order,defaults={'pickup_address':order.merchant.business_profile.address,'dropoff_address':order.delivery_address})
    return JsonResponse({'success':True,'booking_id':booking.pk,'status':booking.status,'note':'Booking request recorded; courier dispatch integration pending.'})
