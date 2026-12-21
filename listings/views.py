from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView
from django.utils.translation import gettext as _


from chat.models import has_sent_offer, offer_sender
from users.models import Campus, user_campus

from .forms import ListingForm
from .models import CATEGORY_LOOK, CATEGORY_TILE_LABEL, FREE_LOOK, Listing


class ListingListView(ListView):
    """Browse listings (open to everyone), with search and filters taken from the query string."""
    template_name = 'listings/listing_list.html'
    context_object_name = 'listings'
    paginate_by = 12

    def get_queryset(self):
        params = self.request.GET
        listings = self.for_sale_to_user(Listing.objects.select_related('seller').with_reviewing_count())

        query = params.get('q', '').strip()
        if query:
            listings = listings.filter(Q(title__icontains=query) | Q(description__icontains=query))
        if params.get('category') in Listing.Category.values:
            listings = listings.filter(category=params['category'])
        # Students are already limited to their own campus; only visitors pick one.
        if not user_campus(self.request.user) and params.get('campus') in Campus.values:
            listings = listings.filter(campus=params['campus'])
        if params.get('free'):
            listings = listings.filter(price=0)
        if not params.get('show_sold'):
            listings = listings.exclude(status=Listing.Status.SOLD)
        return listings

    def for_sale_to_user(self, listings):
        """Students only browse what they can buy: items on their own campus, minus their own
        listings (those are on the profile page)."""
        listings = listings.visible_to(self.request.user)
        if self.request.user.is_authenticated:
            listings = listings.exclude(seller=self.request.user)
        return listings

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        querystring = self.request.GET.copy()
        querystring.pop('page', None)
        context.update({
            'category_tiles': self.category_tiles(),
            'current_category': Listing.Category(self.request.GET['category']).label
            if self.request.GET.get('category') in Listing.Category.values else '',
            'categories': Listing.Category.choices,
            'campuses': Campus.choices,
            # A student's own campus: shown instead of the campus filter, which only visitors get.
            'my_campus': Campus(campus).label if (campus := user_campus(self.request.user)) else '',
            'filters': self.request.GET,
            # Keeps the current filters when moving between pages.
            'querystring': querystring.urlencode(),
        })
        return context


    def category_tiles(self):
        """The coloured category tiles: each one filters by its category (or turns the filter off
        if it's already on), keeping the search words and campus."""
        params = self.request.GET
        on_sale = self.for_sale_to_user(Listing.objects.filter(status=Listing.Status.AVAILABLE))
        counts = dict(on_sale.values_list('category').annotate(n=Count('id')).order_by())
        keep = params.copy()
        for key in ['page', 'category', 'free']:
            keep.pop(key, None)

        def link(**extra):
            query = keep.copy()
            query.update(extra)
            return '?' + query.urlencode() if query else '?'

        tiles = []
        for value, label in Listing.Category.choices:
            emoji, colour = CATEGORY_LOOK[value]
            active = params.get('category') == value
            tiles.append({
                'label': label, 'short_label': CATEGORY_TILE_LABEL.get(value, label), 'emoji': emoji, 'colour': colour, 'count': counts.get(value, 0),
                'active': active, 'url': link() if active else link(category=value),
            })
        emoji, colour = FREE_LOOK
        active = bool(params.get('free'))
        tiles.append({
            'label': _('Free stuff'), 'short_label': _('Free stuff'), 'emoji': emoji, 'colour': colour,
            'count': on_sale.filter(price=0).count(),
            'active': active, 'url': link() if active else link(free='1'),
        })
        return tiles


class ListingDetailView(DetailView):
    """Anyone can view a listing; only logged-in users see the seller's WhatsApp contact."""
    model = Listing
    template_name = 'listings/listing_detail.html'
    context_object_name = 'listing'

    def get_queryset(self):
        # Another campus's listing is "not found" for a student, even from a shared link.
        return (Listing.objects.visible_to(self.request.user)
                .select_related('seller__profile').with_reviewing_count())

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        listing = self.object
        logged_in = self.request.user.is_authenticated
        is_owner = listing.seller == self.request.user
        context.update({
            'is_owner': is_owner,
            # The seller's phone number is never sent to visitors who aren't logged in.
            'whatsapp_url': listing.whatsapp_url(self.request) if logged_in else None,
            'statuses': Listing.Status.choices,
            # Opened by the seller from a purchase offer in the chat: marking it sold records its sender.
            'offer_buyer': offer_sender(self.request.GET.get('offer', ''), listing) if is_owner else None,
            'offer_sent': logged_in and not is_owner and has_sent_offer(self.request.user, listing),
        })
        return context


class ListingCreateView(LoginRequiredMixin, CreateView):
    model = Listing
    form_class = ListingForm
    template_name = 'listings/listing_form.html'

    def dispatch(self, request, *args, **kwargs):
        # Buyers contact sellers on WhatsApp, so a seller must have a number first.
        if request.user.is_authenticated and not request.user.profile.whatsapp_number:
            messages.warning(request, _('Add your WhatsApp number before posting, so buyers can contact you.'))
            return redirect('profile')
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'user': self.request.user}

    def get_initial(self):
        return {'campus': self.request.user.profile.campus}

    def form_valid(self, form):
        form.instance.seller = self.request.user
        messages.success(self.request, _('Your listing is live!'))
        return super().form_valid(form)


class SellerListingMixin(LoginRequiredMixin):
    """Only the seller can edit or delete a listing; anyone else gets a 404."""

    def get_queryset(self):
        return Listing.objects.filter(seller=self.request.user)


class ListingUpdateView(SellerListingMixin, UpdateView):
    form_class = ListingForm
    template_name = 'listings/listing_form.html'

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'user': self.request.user}

    def form_valid(self, form):
        messages.success(self.request, _('Listing updated.'))
        return super().form_valid(form)


class ListingDeleteView(SellerListingMixin, DeleteView):
    template_name = 'listings/listing_confirm_delete.html'
    context_object_name = 'listing'
    success_url = reverse_lazy('profile')

    def form_valid(self, form):
        messages.success(self.request, _('“%(title)s” was deleted.') % {'title': self.object.title})
        return super().form_valid(form)


@login_required
@require_POST
def update_status(request, pk):
    listing = get_object_or_404(Listing, pk=pk, seller=request.user)
    status = request.POST.get('status')
    if status in Listing.Status.values:
        buyer = None
        if status == Listing.Status.SOLD:
            # Sent by the listing page when the seller came from a purchase offer: the offer's sender.
            buyer_id = request.POST.get('buyer', '')
            if buyer_id.isdigit():
                buyer = listing.possible_buyers().filter(pk=buyer_id).first()
            if buyer is None and listing.status == Listing.Status.SOLD:
                buyer = listing.buyer  # already sold: saving the status again keeps the buyer
        listing.set_status(status, buyer=buyer)
        messages.success(request, _('Marked as %(status)s.') % {'status': listing.get_status_display().lower()})
    return redirect(listing)
