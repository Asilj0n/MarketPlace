from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.urls import reverse
from django.utils import timezone

from listings.models import Listing


class ConversationQuerySet(models.QuerySet):
    def for_user(self, user):
        return self.filter(Q(user1=user) | Q(user2=user))

    def between(self, a, b):
        """The conversation between two users, in either order (or none)."""
        low, high = sorted([a, b], key=lambda user: user.pk)
        return self.filter(user1=low, user2=high)


class Conversation(models.Model):
    """One chat per pair of users. user1 always has the smaller id, so each pair has a single row."""
    user1 = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    user2 = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    # When each person last opened the chat; messages after this are unread for them.
    user1_read_at = models.DateTimeField(null=True, blank=True)
    user2_read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(default=timezone.now, db_index=True)  # time of the last message

    objects = ConversationQuerySet.as_manager()

    class Meta:
        ordering = ['-updated_at']
        constraints = [
            models.UniqueConstraint(fields=['user1', 'user2'], name='unique_conversation_pair'),
            models.CheckConstraint(condition=Q(user1__lt=F('user2')), name='conversation_user1_lt_user2'),
        ]

    def __str__(self):
        return f'{self.user1} ↔ {self.user2}'

    def get_absolute_url(self):
        return reverse('chat:conversation', kwargs={'pk': self.pk})

    @classmethod
    def get_or_create_between(cls, a, b):
        if a == b:
            raise ValueError("Users can't chat with themselves.")
        low, high = sorted([a, b], key=lambda user: user.pk)
        conversation, _ = cls.objects.get_or_create(user1=low, user2=high)
        return conversation

    def has_member(self, user):
        return user.pk in (self.user1_id, self.user2_id)

    def other_user(self, user):
        return self.user2 if user.pk == self.user1_id else self.user1

    def mark_read(self, user):
        field = 'user1_read_at' if user.pk == self.user1_id else 'user2_read_at'
        setattr(self, field, timezone.now())
        self.save(update_fields=[field])

    def unread_messages_for(self, user):
        read_at = self.user1_read_at if user.pk == self.user1_id else self.user2_read_at
        unread = self.messages.exclude(sender=user)
        return unread.filter(created_at__gt=read_at) if read_at else unread


def unread_messages(user):
    """Every message sent to this user that they haven't seen yet, across all their chats."""
    return Message.objects.exclude(sender=user).filter(
        Q(conversation__user1=user)
        & (Q(conversation__user1_read_at__isnull=True) | Q(created_at__gt=F('conversation__user1_read_at')))
        | Q(conversation__user2=user)
        & (Q(conversation__user2_read_at__isnull=True) | Q(created_at__gt=F('conversation__user2_read_at')))
    )


class Message(models.Model):
    class Kind(models.TextChoices):
        TEXT = 'text', 'Message'
        PURCHASE_REQUEST = 'purchase_request', 'Purchase request'

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.TEXT)
    body = models.TextField(max_length=2000)
    # The items a purchase request is about (one, or several from the same seller).
    # A deleted listing simply drops out of the list.
    listings = models.ManyToManyField(Listing, blank=True, related_name='+')
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['created_at', 'pk']

    def __str__(self):
        return f'{self.sender}: {self.body[:40]}'

    @property
    def is_purchase_request(self):
        return self.kind == self.Kind.PURCHASE_REQUEST


def send_message(conversation, sender, body, kind=Message.Kind.TEXT, listings=()):
    message = Message.objects.create(conversation=conversation, sender=sender, body=body, kind=kind)
    if listings:
        message.listings.set(listings)
    # Sending counts as reading: the sender has seen everything up to their own message.
    conversation.updated_at = message.created_at
    if sender.pk == conversation.user1_id:
        conversation.user1_read_at = message.created_at
    else:
        conversation.user2_read_at = message.created_at
    conversation.save(update_fields=['updated_at', 'user1_read_at', 'user2_read_at'])
    return message


def has_sent_offer(buyer, listing):
    """Whether this student already sent the seller a purchase offer for this listing."""
    return Message.objects.filter(kind=Message.Kind.PURCHASE_REQUEST, sender=buyer, listings=listing).exists()


def offer_sender(offer_id, listing):
    """Who sent purchase offer offer_id for this listing (None if it isn't one).

    The seller opens their listing from an offer in the chat; marking it sold there records this
    student as the buyer."""
    if not str(offer_id).isdigit():
        return None
    offer = (Message.objects.filter(pk=offer_id, kind=Message.Kind.PURCHASE_REQUEST, listings=listing)
             .exclude(sender=listing.seller_id).select_related('sender').first())
    return offer.sender if offer else None


def price_text(listing):
    return 'free' if listing.is_free else f'{listing.price} {listing.currency}'


def send_purchase_request(buyer, listings):
    """The "I'd like to buy" message, for one listing or several from the same seller."""
    listings = list(listings)
    seller = listings[0].seller
    assert all(listing.seller_id == seller.pk for listing in listings)
    conversation = Conversation.get_or_create_between(buyer, seller)
    if len(listings) == 1:
        listing = listings[0]
        body = (
            f'Hi {seller.username}! I\'d like to buy "{listing.title}" ({price_text(listing)}). '
            f'Is it still available? When and where would be good to meet?'
        )
    else:
        items = ', '.join(f'"{listing.title}" ({price_text(listing)})' for listing in listings)
        body = (
            f"Hi {seller.username}! I'd like to buy these items from you: {items}. "
            f'Are they still available? I could pick them all up at once. When and where would be good to meet?'
        )
    return send_message(conversation, buyer, body, kind=Message.Kind.PURCHASE_REQUEST, listings=listings)
