import re
from datetime import date

from django.conf import settings

from listings.models import CATEGORY_LOOK, Listing
from users.models import Campus, user_campus


def site_footer(request):
    """What the footer on every page needs: contact details, category links and campuses."""
    contact = dict(getattr(settings, 'SITE_CONTACT', {}))
    contact['whatsapp'] = re.sub(r'\D', '', contact.get('phone', ''))
    return {
        'site_contact': contact,
        'footer_categories': [
            {'value': value, 'label': label, 'emoji': CATEGORY_LOOK.get(value, ('', ''))[0]}
            for value, label in Listing.Category.choices
        ],
        # A student only sees their own campus, so the footer only links to that one.
        'footer_campuses': [(c, Campus(c).label)] if (c := user_campus(request.user)) else Campus.choices,
        'footer_year': date.today().year,
    }
