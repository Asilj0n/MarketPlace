from django import forms
from django.utils.translation import gettext_lazy as _

from mysite.forms import BootstrapFormMixin, validate_image_size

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

    def clean_image(self):
        return validate_image_size(self.cleaned_data.get('image'))

    def clean_image_2(self):
        return validate_image_size(self.cleaned_data.get('image_2'))

    def clean_image_3(self):
        return validate_image_size(self.cleaned_data.get('image_3'))
