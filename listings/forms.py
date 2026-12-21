from django import forms
from django.utils.translation import gettext_lazy as _

from mysite.forms import BootstrapFormMixin, validate_image_size

from users.models import user_campus

from .models import Listing


class PhotoInput(forms.ClearableFileInput):
    """A photo slot: the preview above it opens the file picker, plus a small "Remove" tick box."""
    template_name = 'listings/widgets/photo_input.html'
    clear_checkbox_label = _('Remove')


class ListingForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Listing
        fields = ['title', 'description', 'category', 'condition', 'price', 'campus', 'image', 'image_2', 'image_3']
        labels = {'image': _('Main photo'), 'image_2': _('Photo 2'), 'image_3': _('Photo 3')}
        widgets = {
            'description': forms.Textarea(attrs={'rows': 5}),
            'price': forms.NumberInput(attrs={'min': 0}),
            'image': PhotoInput, 'image_2': PhotoInput, 'image_3': PhotoInput,
        }

    PHOTO_FIELDS = ('image', 'image_2', 'image_3')

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # A student's listings always go on their own campus, the only one their buyers can see.
        # Accounts without a campus (e.g. admins) still pick one.
        self.campus = user_campus(user) if user is not None else ''
        if self.campus:
            del self.fields['campus']

    def save(self, commit=True):
        if self.campus:
            self.instance.campus = self.campus
        return super().save(commit)

    def clean_image(self):
        return validate_image_size(self.cleaned_data.get('image'))

    def clean_image_2(self):
        return validate_image_size(self.cleaned_data.get('image_2'))

    def clean_image_3(self):
        return validate_image_size(self.cleaned_data.get('image_3'))
