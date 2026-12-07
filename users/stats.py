"""Buying and selling statistics for the profile page."""
from collections import Counter, defaultdict
from datetime import date

from django.utils import timezone
from django.utils.formats import date_format

from listings.models import Listing
from users.models import CAMPUS_CURRENCY

MONTHS = 6


def money(amount):
    """1234567 -> '1 234 567'."""
    return f'{amount:,}'.replace(',', ' ')


def last_months(count=MONTHS):
    """(year, month) of the last `count` months, oldest first, this month last."""
    today = timezone.localdate()
    year, month = today.year, today.month
    months = []
    for _ in range(count):
        months.append((year, month))
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return months[::-1]


def month_key(dt):
    local = timezone.localtime(dt)
    return local.year, local.month


def trade_stats(user):
    bought = list(
        Listing.objects.filter(buyer=user, status=Listing.Status.SOLD)
        .select_related('seller').order_by('-sold_at')
    )
    sold = list(user.listings.filter(status=Listing.Status.SOLD).order_by('-sold_at'))

    spent, earned = Counter(), Counter()
    # currency -> (year, month) -> amount
    spent_by_month, earned_by_month = defaultdict(Counter), defaultdict(Counter)
    for listing in bought:
        price = listing.sold_price or 0
        spent[listing.currency] += price
        if listing.sold_at:
            spent_by_month[listing.currency][month_key(listing.sold_at)] += price
    for listing in sold:
        price = listing.sold_price or 0
        earned[listing.currency] += price
        if listing.sold_at:
            earned_by_month[listing.currency][month_key(listing.sold_at)] += price

    # One chart per currency the user has traded in; their own campus currency first.
    home = CAMPUS_CURRENCY.get(user.profile.campus, '')
    currencies = sorted(set(spent) | set(earned), key=lambda c: (c != home, -(spent[c] + earned[c]), c))
    months = last_months()
    charts = []
    for currency in currencies:
        rows = [(spent_by_month[currency][m], earned_by_month[currency][m]) for m in months]
        top = max([s for s, e in rows] + [e for s, e in rows] + [0])
        charts.append({
            'currency': currency,
            'has_data': top > 0,
            'months': [
                {
                    'label': date_format(date(y, m, 1), 'M'),  # month name in the page's language
                    'spent': money(s), 'earned': money(e),
                    # Bar heights as a share of the tallest bar; a tiny stub for small non-zero values.
                    'spent_pct': max(round(s * 100 / top), 3) if s else 0,
                    'earned_pct': max(round(e * 100 / top), 3) if e else 0,
                }
                for (y, m), (s, e) in zip(months, rows)
            ],
        })

    def totals(counter):
        return [(c, money(counter[c])) for c in currencies if c in counter]

    net = [(c, earned[c] - spent[c]) for c in currencies]
    return {
        'bought': bought,
        'sold': sold,
        'bought_count': len(bought),
        'sold_count': len(sold),
        'spent': totals(spent),
        'earned': totals(earned),
        'net': [(c, money(abs(n)), n >= 0) for c, n in net],
        'free_received': sum(1 for l in bought if not l.sold_price),
        'free_given': sum(1 for l in sold if not l.sold_price),
        'charts': charts,
    }
