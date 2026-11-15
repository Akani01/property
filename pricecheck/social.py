"""PriceCheck social integration using existing hiring Post/Rating/Comment models.
No PriceCheck review models or migrations are required.
"""
from urllib.parse import urlencode
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Avg, Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST
from hiring.models import Post, Rating, Comment
from .models import Product, Offer, MerchantAccount


def _marker(product_id):
    return f'pricecheck-product-{product_id}'


def _social_post(product, create=False, author=None):
    marker = _marker(product.pk)
    # Exact token match avoids confusing product 12 with product 123.
    qs = Post.objects.filter(tags=marker, post_type='general').order_by('pk')
    post = qs.first()
    if post or not create:
        return post
    if author is None:
        raise ValueError('An author is required for a new product social post')
    # Concurrent first reviews can create duplicates without a DB unique key.
    # Lock the product row to serialize creation of its social post.
    with transaction.atomic():
        Product.objects.select_for_update().get(pk=product.pk)
        post = Post.objects.filter(tags=marker, post_type='general').order_by('pk').first()
        if not post:
            post = Post.objects.create(
                author=author, post_type='general', title=product.name[:200],
                content=f'PriceCheck product: {product.name}', tags=marker,
                visibility='public', is_published=True,
            )
        return post


def _picture(request, product):
    img = product.gallery_images.order_by('position').first()
    if img and img.image:
        return request.build_absolute_uri(img.image.url)
    url = product.image_url or ''
    if url.startswith(('https://', 'http://')):
        return url
    if url.startswith('/'):
        return request.build_absolute_uri(url)
    return ''


@require_GET
def product_page(request, pk):
    get_object_or_404(Product, pk=pk)
    return redirect('/?'+urlencode({'pricecheck_product':pk}))


@require_GET
def product_reviews(request, pk):
    product = get_object_or_404(Product, pk=pk)
    post = _social_post(product)
    if not post:
        return JsonResponse({'success': True, 'average': 0, 'count': 0, 'reviews': []})
    ratings = Rating.objects.filter(post=post)
    summary = ratings.aggregate(average=Avg('rating'), count=Count('pk'))
    # Existing hiring.Comment is post-based; comments are not a separate product model.
    comments = (Comment.objects.filter(post=post, parent_comment__isnull=True)
                .select_related('author').order_by('-created_at')[:30])
    ratings_by_user = dict(ratings.values_list('user_id', 'rating'))
    return JsonResponse({
        'success': True, 'average': round(summary['average'] or 0, 1),
        'count': summary['count'],
        'reviews': [
            {'rating': ratings_by_user.get(c.author_id), 'comment': c.content,
             'author': c.author.get_username(), 'date': c.created_at.date().isoformat()}
            for c in comments
        ],
    })


@login_required
@require_POST
def submit_review(request, pk):
    product = get_object_or_404(Product, pk=pk)
    try:
        score = int(request.POST.get('rating', ''))
    except (ValueError, TypeError):
        score = 0
    if score not in range(1, 6):
        return JsonResponse({'success': False, 'error': 'Choose 1 to 5 stars'}, status=400)
    comment = request.POST.get('comment', '').strip()[:1500]
    with transaction.atomic():
        merchant = (MerchantAccount.objects.filter(retailer__offers__product=product)
                    .select_related('owner').order_by('pk').first())
        post = _social_post(product, create=True, author=merchant.owner if merchant else request.user)
        Rating.objects.update_or_create(user=request.user, post=post, defaults={'rating': score})
        if comment:
            Comment.objects.update_or_create(post=post, author=request.user, parent_comment=None, defaults={'content': comment})
        agg = Rating.objects.filter(post=post).aggregate(avg=Avg('rating'), count=Count('pk'))
        Post.objects.filter(pk=post.pk).update(
            average_rating=agg['avg'] or 0, rating_count=agg['count'],
            comment_count=Comment.objects.filter(post=post).count(),
        )
    return JsonResponse({'success': True, 'average': round(agg['avg'] or 0, 1), 'count': agg['count']})


@login_required
@require_GET
def message_seller_link(request, offer_id):
    offer = get_object_or_404(Offer, pk=offer_id, available=True, retailer__active=True)
    merchant = MerchantAccount.objects.filter(retailer=offer.retailer).first()
    if not merchant:
        return JsonResponse({'success': False, 'error': 'Seller has no OppoGlobe merchant account'}, status=404)
    if merchant.owner_id == request.user.pk:
        return JsonResponse({'success': False, 'error': 'You cannot message yourself'}, status=400)
    # Existing hiring messaging page handles conversation creation.
    return redirect('/messaging/?' + urlencode({
        'user_id': merchant.owner_id,
        'property': f'Product: {offer.product.name} (offer #{offer.pk})',
    }))
