def cart_count(request):
    """The listings in the user's wishlist: listing cards show their bookmark icon filled in."""
    if request.user.is_authenticated:
        ids = set(request.user.cart_items.values_list('listing_id', flat=True))
        return {'cart_count': len(ids), 'cart_listing_ids': ids}
    return {'cart_count': 0, 'cart_listing_ids': set()}
