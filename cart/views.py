from collections import defaultdict

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.utils.translation import gettext as _

from chat.models import Conversation, send_purchase_request
from listings.models import Listing

from .models import CartItem

SUGGESTION_COUNT = 4


def wants_json(request):
    """The bookmark icon on listing cards saves and removes without reloading the page."""
    return request.headers.get('X-Requested-With') == 'fetch'


def saved_reply(request, listing_pk, saved, message, ok=True):
    if wants_json(request):
        return JsonResponse({'saved': saved, 'message': str(message)}, status=200 if ok else 400)
    (messages.success if ok else messages.error)(request, message)
    return None


def redirect_back(request, fallback):
    """Go back to the page the button was on (the listing or the cart), if it's on this site."""
    next_url = request.POST.get('next')
    if next_url and url_has_allowed_host_and_scheme(next_url, {request.get_host()}, request.is_secure()):
        return redirect(next_url)
    return redirect(fallback)


def suggestions_for(user, items):
    """"You might also like": available items in the categories the student saved, their campus first."""
    saved_ids = [item.listing_id for item in items]
    candidates = (
        Listing.objects.filter(status=Listing.Status.AVAILABLE)
        .exclude(seller=user).exclude(pk__in=saved_ids)
        .select_related('seller').with_reviewing_count()
    )
    categories = {item.listing.category for item in items}
    picked = list(candidates.filter(category__in=categories)) if categories else []
    campus = user.profile.campus
    picked.sort(key=lambda listing: listing.campus != campus)  # stable: newest first within each group
    picked = picked[:SUGGESTION_COUNT]
    if len(picked) < SUGGESTION_COUNT:  # Not enough similar ones: top up with the newest listings.
        picked += list(candidates.exclude(pk__in=[listing.pk for listing in picked])[:SUGGESTION_COUNT - len(picked)])
    return picked


@login_required
def cart_detail(request):
    user = request.user
    items = list(CartItem.objects.filter(user=user).select_related('listing__seller__profile'))

    # How many students saved each listing, so we can say "3 other students have this in their cart".
    saved_by = dict(
        CartItem.objects.filter(listing__in=[item.listing_id for item in items])
        .values_list('listing').annotate(n=Count('id'))
    )
    chats = {
        conversation.other_user(user).pk: conversation.get_absolute_url()
        for conversation in Conversation.objects.for_user(user)
    }
    for item in items:
        item.others_saving = saved_by.get(item.listing_id, 1) - 1
        item.chat_url = chats.get(item.listing.seller_id, '')

    current = [item for item in items if not item.is_sold]
    sold = [item for item in items if item.is_sold]

    # "You have 2 items from timur: ask about both in one message."
    by_seller = defaultdict(list)
    for item in current:
        if item.can_request:
            by_seller[item.listing.seller].append(item)
    bundles = [{'seller': seller, 'items': group} for seller, group in by_seller.items() if len(group) > 1]

    # Campuses use different currencies, so add up each currency separately.
    totals = defaultdict(int)
    for item in current:
        totals[item.listing.currency] += item.listing.price

    return render(request, 'cart/cart_detail.html', {
        'items': current,
        'sold_items': sold,
        'bundles': bundles,
        'totals': sorted(totals.items()),
        'price_drop_count': sum(1 for item in current if item.price_drop),
        'requested_count': sum(1 for item in current if item.requested_at),
        'suggestions': suggestions_for(user, items),
    })


@login_required
@require_POST
def add_to_cart(request, pk):
    """Save a listing to the wishlist. The seller isn't contacted until "I want to buy"."""
    listing = get_object_or_404(Listing, pk=pk)
    if listing.seller == request.user:
        reply = saved_reply(request, pk, False, _('That’s your own listing, so it can’t go in your wishlist.'), ok=False)
    elif listing.status == Listing.Status.SOLD:
        reply = saved_reply(request, pk, False, _('Sorry, “%(title)s” has already been sold.') % {'title': listing.title}, ok=False)
    else:
        CartItem.objects.get_or_create(
            user=request.user, listing=listing, defaults={'price_when_added': listing.price}
        )
        reply = saved_reply(request, pk, True, _('“%(title)s” was saved to your wishlist.') % {'title': listing.title})
    return reply or redirect_back(request, listing)


@login_required
@require_POST
def remove_from_cart(request, pk):
    CartItem.objects.filter(user=request.user, listing_id=pk).delete()
    reply = saved_reply(request, pk, False, _('Removed from your wishlist.'))
    return reply or redirect_back(request, 'cart:detail')


def send_request(request, items):
    """Send one "I'd like to buy" message for these cart items (all from the same seller)."""
    listings = [item.listing for item in items]
    send_purchase_request(request.user, listings)
    CartItem.objects.filter(pk__in=[item.pk for item in items]).update(requested_at=timezone.now())
    seller = listings[0].seller.username
    if len(listings) == 1:
        text = _('We messaged %(seller)s that you’d like to buy “%(title)s”. Continue in Chat.') % {'seller': seller, 'title': listings[0].title}
    else:
        text = _('We messaged %(seller)s that you’d like to buy %(count)s items. Continue in Chat.') % {'seller': seller, 'count': len(listings)}
    messages.success(request, text)


@login_required
@require_POST
def request_item(request, pk):
    """The "I want to buy" button on a cart item (pk is the listing's id)."""
    item = get_object_or_404(CartItem.objects.select_related('listing__seller'), user=request.user, listing_id=pk)
    if item.requested_at:
        messages.info(request, _('You already messaged the seller about this item.'))
    elif item.is_sold:
        messages.error(request, _('Sorry, “%(title)s” has already been sold.') % {'title': item.listing.title})
    else:
        send_request(request, [item])
    return redirect_back(request, 'cart:detail')


@login_required
@require_POST
def request_bundle(request, seller_pk):
    """Ask one seller about every cart item of theirs that hasn't been asked about yet."""
    items = [
        item for item in CartItem.objects.filter(user=request.user, listing__seller_id=seller_pk)
        .select_related('listing__seller')
        if item.can_request
    ]
    if items:
        send_request(request, items)
    return redirect('cart:detail')


@login_required
@require_POST
def clear_sold(request):
    CartItem.objects.filter(user=request.user, listing__status=Listing.Status.SOLD).delete()
    messages.success(request, _('Removed the sold items from your wishlist.'))
    return redirect('cart:detail')
