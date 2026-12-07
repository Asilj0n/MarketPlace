import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.db import transaction
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.translation import gettext as _, gettext_lazy

from listings.models import Listing

from .forms import ProfileForm, RegisterForm
from .models import PendingRegistration
from .stats import trade_stats

logger = logging.getLogger(__name__)


def send_activation_email(request, pending, token):
    activation_url = request.build_absolute_uri(reverse('activate', args=[token]))
    message = render_to_string('users/activation_email.txt', {
        'username': pending.username,
        'activation_url': activation_url,
        'hours': settings.ACCOUNT_ACTIVATION_HOURS,
    })
    send_mail('Verify your email for MarketPlace', message, None, [pending.email])


def register(request):
    if request.user.is_authenticated:
        return redirect('listings:index')
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            PendingRegistration.delete_expired()
            pending, token = form.create_pending()
            try:
                send_activation_email(request, pending, token)
            except Exception:
                logger.exception('Could not send activation email to %s', pending.email)
                pending.delete()
                form.add_error(None, _('We could not send the verification email right now. '
                                       'Please try again in a few minutes.'))
            else:
                messages.success(
                    request,
                    _('Almost done, %(username)s! We sent a verification link to %(email)s. '
                      'Open it to create your account, then log in.') % {'username': pending.username, 'email': pending.email},
                )
                if settings.EMAIL_BACKEND.endswith('console.EmailBackend'):
                    messages.warning(
                        request,
                        _('Email sending is not set up yet, so the link was printed in the server '
                          'terminal instead. Add a Gmail app password to the .env file to send real emails.'),
                    )
                return redirect('login')
    else:
        form = RegisterForm()
    return render(request, 'users/register.html', {
        'form': form,
        'email_domain': settings.ALLOWED_EMAIL_DOMAIN,
    })


INVALID_LINK_MESSAGE = gettext_lazy('This verification link is invalid, has expired or has already been used. '
                                    'If you have not verified your email yet, please sign up again.')


def activate(request, token):
    pending = PendingRegistration.get_valid(token)
    if pending is None:
        messages.error(request, INVALID_LINK_MESSAGE)
        return redirect('login')

    # Opening the link only shows a confirm button. Email security scanners open links
    # automatically, so the account is only created when a person presses the button.
    if request.method != 'POST':
        return render(request, 'users/activate.html', {'pending': pending})

    with transaction.atomic():
        if User.objects.filter(email__iexact=pending.email).exists():
            pending.delete()
            messages.error(request, _('An account with this email already exists. Please log in.'))
            return redirect('login')
        if User.objects.filter(username__iexact=pending.username).exists():
            pending.delete()
            messages.error(request, _('Sorry, the username “%(username)s” was taken while you were '
                                      'verifying. Please sign up again with another username.') % {'username': pending.username})
            return redirect('register')

        user = User(username=pending.username, email=pending.email, password=pending.password)
        user.save()  # the post_save signal creates the profile
        profile = user.profile
        profile.campus = pending.campus
        profile.whatsapp_number = pending.whatsapp_number
        profile.save()
        pending.delete()

    messages.success(request, _('Your email is verified and your account is ready. You can log in now.'))
    return redirect('login')


@login_required
def profilepage(request):
    profile = request.user.profile
    if request.method == 'POST':
        form = ProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, _('Your profile has been updated.'))
            return redirect('profile')
        # Errors: the page opens with the edit form already expanded.
        profile.refresh_from_db()
    else:
        form = ProfileForm(instance=profile)

    # Items still on sale first, then sold ones (newest first within each group).
    my_listings = sorted(request.user.listings.with_reviewing_count(), key=lambda l: l.status == Listing.Status.SOLD)
    return render(request, 'users/profile.html', {
        'form': form,
        'my_listings': my_listings,
        'active_count': sum(1 for l in my_listings if l.status != Listing.Status.SOLD),
        'stats': trade_stats(request.user),
        'tab': 'bought' if request.GET.get('tab') == 'bought' else 'selling',
    })
