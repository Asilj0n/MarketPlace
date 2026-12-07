def cart_count(request):
    """The listings in the user's cart: the navbar shows how many, listing cards show "In your cart"."""
    if request.user.is_authenticated:
        ids = set(request.user.cart_items.values_list('listing_id', flat=True))
        return {'cart_count': len(ids), 'cart_listing_ids': ids}
    return {'cart_count': 0, 'cart_listing_ids': set()}
