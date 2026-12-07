from django import forms


class MessageForm(forms.Form):
    body = forms.CharField(
        max_length=2000,
        widget=forms.Textarea(attrs={
            'rows': 1,
            'placeholder': 'Write a message…',
            'class': 'form-control chat-input',
            'aria-label': 'Message',
            'autocomplete': 'off',
        }),
    )
