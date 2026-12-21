import hashlib
import re
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Campus(models.TextChoices):
    NARYN = 'naryn', _('Naryn')
    KHOROG = 'khorog', _('Khorog')
    TEKELI = 'tekeli', _('Tekeli')


# Local currency for prices listed on each campus, as it is written after a price ("1 200 som").
CAMPUS_CURRENCY = {
    Campus.NARYN: _('som'),
    Campus.KHOROG: _('somoni'),
    Campus.TEKELI: _('tenge'),
}


def currency_for(campus):
    """The currency name for a campus, in the page's language ('' for an unknown campus)."""
    return str(CAMPUS_CURRENCY.get(campus, ''))


def user_campus(user):
    """The campus a signed-in student belongs to, or '' (logged-out visitors, accounts without one).

    Students only see listings from their own campus; '' means no campus limit."""
    if not user.is_authenticated:
        return ''
    profile = getattr(user, 'profile', None)
    return profile.campus if profile else ''


def normalize_phone_number(value):
    """Turn '+996 (555) 12-34-56' into '+996555123456', or raise ValidationError."""
    cleaned = re.sub(r'[\s\-().]', '', value or '')
    if not re.fullmatch(r'\+?\d{9,15}', cleaned):
        raise ValidationError(
            _('Enter a valid WhatsApp number with the country code, e.g. +996 555 123 456.')
        )
    return '+' + cleaned.lstrip('+')


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    image = models.ImageField(upload_to='profile_pictures', blank=True)
    campus = models.CharField(max_length=20, choices=Campus.choices, blank=True)
    whatsapp_number = models.CharField(
        max_length=20,
        blank=True,
        help_text=_('Include the country code, e.g. +996 555 123 456.'),
    )

    def __str__(self):
        return self.user.username

    @property
    def whatsapp_digits(self):
        """The number as wa.me links expect it: digits only, no '+'."""
        return re.sub(r'\D', '', self.whatsapp_number)


class PendingRegistration(models.Model):
    """A sign-up waiting for email verification. The real User is only created on activation."""
    username = models.CharField(max_length=150)
    email = models.EmailField()
    campus = models.CharField(max_length=20, choices=Campus.choices)
    whatsapp_number = models.CharField(max_length=20)
    password = models.CharField(max_length=128)  # already hashed, never the raw password
    token_hash = models.CharField(max_length=64, unique=True)  # sha256 of the token in the email link
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.username} <{self.email}>'

    @staticmethod
    def hash_token(token):
        return hashlib.sha256(token.encode()).hexdigest()

    @classmethod
    def expiry_cutoff(cls):
        return timezone.now() - timedelta(hours=settings.ACCOUNT_ACTIVATION_HOURS)

    @classmethod
    def delete_expired(cls):
        cls.objects.filter(created_at__lt=cls.expiry_cutoff()).delete()

    @classmethod
    def get_valid(cls, token):
        """The pending sign-up for this token, or None if it doesn't exist or has expired."""
        return cls.objects.filter(
            token_hash=cls.hash_token(token), created_at__gte=cls.expiry_cutoff()
        ).first()
