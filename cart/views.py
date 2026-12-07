from collections import defaultdict
from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from listings.models import Listing

from .models import CartItem


def redirect_back(request, fallback):
    """Go back to the page the button was on (the listing or the cart), if it's on this site."""
    next_url = request.POST.get('next')
    if next_url and url_has_allowed_host_and_scheme(next_url, {request.get_host()}, request.is_secure()):
        return redirect(next_url)
    return redirect(fallback)


def whatsapp_url_for_items(seller, items):
    """One WhatsApp message to a seller asking about every available item from them in the cart."""
    digits = seller.profile.whatsapp_digits
    titles = [f'"{item.listing.title}"' for item in items if item.is_available]
    if not digits or not titles:
        return ''
    if len(titles) == 1:
        text = f'Hi! I saw your listing {titles[0]} on MarketPlace. Is it still available?'
    else:
        text = f'Hi! I\'m interested in these items of yours on MarketPlace: {", ".join(titles)}. Are they still available?'
    return f'https://wa.me/{digits}?text={quote(text)}'


@login_required
def cart_detail(request):
    items = list(
        CartItem.objects.filter(user=request.user)
        .select_related('listing__seller__profile')
        .order_by('listing__seller__username', '-added_at')
    )

    # Group by seller: each seller is a separate meetup and a separate WhatsApp chat.
    by_seller = defaultdict(list)
    for item in items:
        by_seller[item.listing.seller].append(item)
    groups = [
        {'seller': seller, 'items': seller_items,
         'whatsapp_url': whatsapp_url_for_items(seller, seller_items),
         'available_count': sum(item.is_available for item in seller_items)}
        for seller, seller_items in by_seller.items()
    ]

    # Campuses use different currencies, so add up each currency separately.
    totals = defaultdict(int)
    for item in items:
        if item.is_available:
            totals[item.listing.currency] += item.listing.price

    available_count = sum(item.is_available for item in items)
    return render(request, 'cart/cart_detail.html', {
        'groups': groups,
        'item_count': len(items),
        'available_count': available_count,
        'unavailable_count': len(items) - available_count,
        'totals': sorted(totals.items()),
    })


@login_required
@require_POST
def add_to_cart(request, pk):
    listing = get_object_or_404(Listing, pk=pk)
    if listing.seller == request.user:
        messages.error(request, "That's your own listing, so it can't go in your cart.")
    elif listing.status != Listing.Status.AVAILABLE:
        messages.error(request, f'Sorry, "{listing.title}" is {listing.get_status_display().lower()}.')
    else:
        _, created = CartItem.objects.get_or_create(user=request.user, listing=listing)
        if created:
            messages.success(request, f'"{listing.title}" was added to your cart.')
    return redirect_back(request, listing)


@login_required
@require_POST
def remove_from_cart(request, pk):
    deleted, _ = CartItem.objects.filter(user=request.user, listing_id=pk).delete()
    if deleted:
        messages.success(request, 'Removed from your cart.')
    return redirect_back(request, 'cart:detail')


@login_required
@require_POST
def remove_unavailable(request):
    CartItem.objects.filter(user=request.user).exclude(
        listing__status=Listing.Status.AVAILABLE
    ).delete()
    messages.success(request, 'Removed the items that are no longer available.')
    return redirect('cart:detail')
