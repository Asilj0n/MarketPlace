from urllib.parse import quote

from django.conf import settings
from django.contrib.auth.models import User
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from users.models import Campus, currency_for, user_campus


# How each category looks on the Browse page's tiles: (emoji, pastel background).
CATEGORY_LOOK = {
    'textbooks': ('📚', '#e6f2ff'),    # books
    'electronics': ('💻', '#fdecea'),  # laptop
    'furniture': ('🛋️', '#e7f6ec'),  # couch
    'clothing': ('👕', '#efeafb'),     # t-shirt
    'sports': ('⚽', '#fff6dc'),           # football
    'other': ('📦', '#eef1f5'),        # package
}
# Shorter names for the tiles, where the full one would take three lines.
CATEGORY_TILE_LABEL = {'textbooks': _('Textbooks')}
FREE_LOOK = ('🎁', '#fde7f3')         # gift


class ListingQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Listings this user may see: a student only sees their own campus (and their own listings,
        wherever they are). Logged-out visitors and accounts without a campus see every campus."""
        campus = user_campus(user)
        if not campus:
            return self
        return self.filter(models.Q(campus=campus) | models.Q(seller=user))

    def with_reviewing_count(self):
        """Adds reviewing_count: how many students have the listing in their cart right now."""
        # Querysets with Count() ignore Meta.ordering, so order them again.
        return self.annotate(
            reviewing_count=models.Count('cart_items', distinct=True)
        ).order_by(*self.query.order_by or Listing._meta.ordering)


class Listing(models.Model):
    class Category(models.TextChoices):
        TEXTBOOKS = 'textbooks', _('Textbooks & study materials')
        ELECTRONICS = 'electronics', _('Electronics')
        FURNITURE = 'furniture', _('Dorm & furniture')
        CLOTHING = 'clothing', _('Clothing & accessories')
        SPORTS = 'sports', _('Sports & outdoors')
        OTHER = 'other', _('Other')

    class Condition(models.TextChoices):
        NEW = 'new', _('New')
        LIKE_NEW = 'like_new', _('Like new')
        GOOD = 'good', _('Good')
        FAIR = 'fair', _('Fair')

    class Status(models.TextChoices):
        AVAILABLE = 'available', _('Available')
        RESERVED = 'reserved', _('Reserved')
        SOLD = 'sold', _('Sold')

    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='listings'
    )
    title = models.CharField(_('title'), max_length=100)
    description = models.TextField(_('description'))
    category = models.CharField(_('category'), max_length=20, choices=Category.choices)
    condition = models.CharField(_('condition'), max_length=20, choices=Condition.choices, default=Condition.GOOD)
    price = models.PositiveIntegerField(_('price'), help_text=_('Enter 0 to give the item away for free.'))
    campus = models.CharField(
        _('campus'), max_length=20, choices=Campus.choices, help_text=_('Where buyers can pick the item up.')
    )
    image = models.ImageField(_('main photo'), upload_to='listings', blank=True)
    # Up to two extra photos, shown when the card is hovered and in the gallery on the listing page.
    image_2 = models.ImageField(_('photo 2'), upload_to='listings', blank=True)
    image_3 = models.ImageField(_('photo 3'), upload_to='listings', blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.AVAILABLE, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    # When it last went back on sale after being reserved or sold ("Available again" in carts).
    available_again_at = models.DateTimeField(null=True, blank=True)
    # Filled in when the seller marks it sold; used for the statistics on profile pages.
    # The buyer is never shown to anyone: it only counts the item in that student's "Bought" list.
    sold_at = models.DateTimeField(null=True, blank=True)
    sold_price = models.PositiveIntegerField(null=True, blank=True)
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='purchases'
    )

    objects = ListingQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        # Close the gaps between photos, so the main photo is always filled when there is any photo
        # (other pages only show the main one).
        photos = [photo for photo in (self.image, self.image_2, self.image_3) if photo]
        photos += [None] * (3 - len(photos))
        for name, photo in zip(('image', 'image_2', 'image_3'), photos):
            setattr(self, name, photo)
            if photo:
                # A moved photo still points at its old field; a new upload would be saved there too.
                photo.field = self._meta.get_field(name)
        super().save(*args, **kwargs)

    @property
    def photos(self):
        """The listing's photos, main photo first."""
        return [photo for photo in (self.image, self.image_2, self.image_3) if photo]

    def get_absolute_url(self):
        return reverse('listings:detail', kwargs={'pk': self.pk})

    @property
    def is_free(self):
        return self.price == 0

    @property
    def currency(self):
        return currency_for(self.campus)

    @property
    def status_badge(self):
        """Bootstrap colour for the status badge."""
        return {
            self.Status.AVAILABLE: 'success',
            self.Status.RESERVED: 'warning',
            self.Status.SOLD: 'secondary',
        }[self.status]

    def set_status(self, status, buyer=None):
        """Change the status, keeping the sale details (date, price, buyer) in step. Saves."""
        now = timezone.now()
        if status == self.Status.AVAILABLE and self.status != status:
            # Back on sale: students who saved it see "Available again" in their cart.
            self.available_again_at = now
        if status == self.Status.SOLD:
            if self.status != status:
                self.sold_at = now
                self.sold_price = self.price  # the listed price is the final price
            self.buyer = buyer
        else:
            self.sold_at = self.sold_price = self.buyer = None
        self.status = status
        self.save()

    def possible_buyers(self):
        """Students who pressed "I want to buy" for this item: the seller can say which one bought it."""
        from chat.models import Message
        ids = (Message.objects.filter(kind=Message.Kind.PURCHASE_REQUEST, listings=self)
               .exclude(sender=self.seller_id).values('sender'))
        return User.objects.filter(pk__in=ids).order_by('username')

    def whatsapp_url(self, request=None):
        """wa.me link to the seller, with a ready-made first message."""
        digits = self.seller.profile.whatsapp_digits
        if not digits:
            return ''
        text = f'Hi! I saw your listing "{self.title}" on MarketPlace. Is it still available?'
        if request is not None:
            text += ' ' + request.build_absolute_uri(self.get_absolute_url())
        return f'https://wa.me/{digits}?text={quote(text)}'
