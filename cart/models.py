from django.conf import settings
from django.db import models

from listings.models import Listing


class CartItem(models.Model):
    """A listing a student saved to their cart (a wishlist). Saving doesn't contact the seller:
    that happens when they press "I want to buy". Each listing is a single item, so no quantity."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='cart_items'
    )
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name='cart_items')
    added_at = models.DateTimeField(auto_now_add=True)
    # The price when it was saved, to show "Price dropped" if the seller lowers it later.
    price_when_added = models.PositiveIntegerField(null=True, blank=True)
    # When the buyer sent the seller their "I'd like to buy" message, if they have.
    requested_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-added_at']
        constraints = [
            models.UniqueConstraint(fields=['user', 'listing'], name='unique_cart_item'),
        ]

    def __str__(self):
        return f'{self.user} → {self.listing}'

    @property
    def is_available(self):
        return self.listing.status == Listing.Status.AVAILABLE

    @property
    def is_sold(self):
        return self.listing.status == Listing.Status.SOLD

    @property
    def can_request(self):
        """Reserved items can still be asked about, in case the deal falls through."""
        return not self.requested_at and not self.is_sold

    @property
    def price_drop(self):
        """How much cheaper it is now than when it was saved (0 if not cheaper)."""
        if self.price_when_added is None:
            return 0
        return max(self.price_when_added - self.listing.price, 0)

    @property
    def is_available_again(self):
        """Reserved or sold at some point after it was saved, and now back on sale."""
        again = self.listing.available_again_at
        return self.is_available and again is not None and again > self.added_at
