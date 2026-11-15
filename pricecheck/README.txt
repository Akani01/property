PRICECHECK SOCIAL - HOMEPAGE INTEGRATION
1. Back up your current files.
2. Replace the Django homepage template with home_UPDATED.html (rename to home.html at its existing template path). This was built from your Nov 14 working 6434-line homepage; it keeps the news and merchant sections.
3. Replace pricecheck/social.py with social.py.
4. Replace pricecheck/urls.py with urls.py.
5. IMPORTANT: In your CURRENT pricecheck/views.py search() function, insert these three lines directly after `products = Product.objects.all()`:
    product_id = request.GET.get('id', '').strip()
    if product_id.isdecimal():
        products = products.filter(pk=int(product_id))
   views_SEARCH_ID_PATCH.py is a reference only; do not replace your full views.py if it has more code.
6. Run python manage.py check and restart Django.
7. Test /?pricecheck_product=3, and the Ratings/Share buttons inside a product card. The old /pricecheck/products/3/share/ now redirects home.
8. Reviews use existing hiring.Post, hiring.Rating and hiring.Comment; no new models or migrations.
9. Seller messaging uses existing /pricecheck/offers/<id>/message/ POST inside the homepage. No new message page is required.
NOTE: This package has not been run against your local Django server. A review must be authenticated; browser share needs HTTPS except localhost.
