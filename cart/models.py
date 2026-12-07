from django.conf import settings
from django.db import models

from listings.models import Listing


class CartItem(models.Model):
    """A listing a buyer has saved to their cart. Each listing is a single item, so no quantity."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='cart_items'
    )
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name='cart_items')
    added_at = models.DateTimeField(auto_now_add=True)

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
