from django import forms
from django.utils.translation import gettext_lazy as _


class MessageForm(forms.Form):
    body = forms.CharField(
        max_length=2000,
        widget=forms.Textarea(attrs={
            'rows': 1,
            'placeholder': _('Write a message…'),
            'class': 'form-control chat-input',
            'aria-label': _('Message'),
            'autocomplete': 'off',
        }),
    )
