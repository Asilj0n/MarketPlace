import secrets

from django import forms
from django.conf import settings
from django.contrib.auth.forms import (
    AuthenticationForm, PasswordResetForm, SetPasswordForm, UserCreationForm,
)
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import User
from django.utils.translation import gettext_lazy as _
from django.utils.text import format_lazy

from mysite.forms import BootstrapFormMixin, validate_image_size

from .models import Campus, PendingRegistration, Profile, normalize_phone_number


class RegisterForm(BootstrapFormMixin, UserCreationForm):
    email = forms.EmailField(
        label=_('Email'),
        help_text=format_lazy(_('Only @{} addresses can register. We will send an activation link there.'), settings.ALLOWED_EMAIL_DOMAIN),
    )
    campus = forms.ChoiceField(label=_('Campus'), choices=Campus.choices)
    whatsapp_number = forms.CharField(
        label=_('WhatsApp number'),
        max_length=25,
        help_text=_('Shown on your listings so buyers can contact you. '
                    'Include the country code, e.g. +996 555 123 456.'),
    )

    field_order = ['username', 'email', 'campus', 'whatsapp_number', 'password1', 'password2']

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ['username', 'email']

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        domain = settings.ALLOWED_EMAIL_DOMAIN.lower()
        if not email.endswith('@' + domain):
            raise forms.ValidationError(
                _('Please use an email address ending in @%(domain)s.') % {'domain': domain}
            )
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(_('An account with this email already exists.'))
        return email

    def clean_whatsapp_number(self):
        return normalize_phone_number(self.cleaned_data['whatsapp_number'])

    def save(self, commit=True):
        raise NotImplementedError('Use create_pending(): users are only created after email verification.')

    def create_pending(self):
        """Store the sign-up until the email is verified. Returns (pending, token for the link)."""
        data = self.cleaned_data
        # Signing up again replaces any earlier unverified attempt with this email.
        PendingRegistration.objects.filter(email=data['email']).delete()
        token = secrets.token_urlsafe(32)
        pending = PendingRegistration.objects.create(
            username=data['username'],
            email=data['email'],
            campus=data['campus'],
            whatsapp_number=data['whatsapp_number'],
            password=make_password(data['password1']),
            token_hash=PendingRegistration.hash_token(token),
        )
        return pending, token


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': _('Wrong username or password. If you just signed up, '
                           'verify your email using the link we sent to your email first.'),
    }


class StyledPasswordResetForm(BootstrapFormMixin, PasswordResetForm):
    email = forms.EmailField(label=_('Email'), max_length=254)


class StyledSetPasswordForm(BootstrapFormMixin, SetPasswordForm):
    pass


class ProfileForm(BootstrapFormMixin, forms.ModelForm):
    remove_photo = forms.BooleanField(required=False, label=_('Remove photo'))

    class Meta:
        model = Profile
        fields = ['campus', 'whatsapp_number', 'image']
        labels = {'campus': _('Campus'), 'whatsapp_number': _('WhatsApp number'), 'image': _('Profile photo')}
        widgets = {'image': forms.FileInput(attrs={'accept': 'image/*'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['campus'].required = True
        self.fields['whatsapp_number'].required = True

    def clean_whatsapp_number(self):
        return normalize_phone_number(self.cleaned_data['whatsapp_number'])

    def clean_image(self):
        return validate_image_size(self.cleaned_data.get('image'))

    def save(self, commit=True):
        profile = super().save(commit=False)
        # A newly chosen photo wins over "Remove photo".
        if self.cleaned_data.get('remove_photo') and 'image' not in self.files:
            profile.image = ''
        if commit:
            profile.save()
        return profile
