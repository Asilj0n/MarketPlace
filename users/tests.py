import re
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import PendingRegistration, normalize_phone_number


def registration_data(**overrides):
    data = {
        'username': 'asiljon',
        'email': 'asiljon.mamajonov_2029@gmail.com',
        'campus': 'naryn',
        'whatsapp_number': '+996 555 123 456',
        'password1': 'Str0ng-pass-123',
        'password2': 'Str0ng-pass-123',
    }
    data.update(overrides)
    return data


def link_in(email_message, path):
    return re.search(rf'https?://\S+{path}\S+/', email_message.body).group(0)


class RegistrationTests(TestCase):
    def test_signup_sends_link_but_creates_no_user(self):
        response = self.client.post(reverse('register'), registration_data())
        self.assertRedirects(response, reverse('login'))

        self.assertFalse(User.objects.exists())
        pending = PendingRegistration.objects.get()
        self.assertEqual(pending.whatsapp_number, '+996555123456')
        self.assertNotEqual(pending.password, 'Str0ng-pass-123')  # stored hashed
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['asiljon.mamajonov_2029@gmail.com'])
        self.assertIn('/activate/', mail.outbox[0].body)

    def test_email_from_other_domain_is_rejected(self):
        for email in ['someone@ucentralasia.org', 'someone@yahoo.com', 'someone@gmail.com.evil.com', 'x@fakegmail.com']:
            response = self.client.post(reverse('register'), registration_data(email=email))
            self.assertContains(response, 'Please use an email address ending in @gmail.com')
        self.assertFalse(PendingRegistration.objects.exists())

    def test_email_already_used_by_a_user_is_rejected(self):
        User.objects.create_user('ab', 'a.b_2029@gmail.com', 'pw')
        response = self.client.post(
            reverse('register'), registration_data(username='other', email='A.B_2029@Gmail.com')
        )
        self.assertContains(response, 'already exists')

    def test_signing_up_again_replaces_unverified_attempt(self):
        self.client.post(reverse('register'), registration_data())
        self.client.post(reverse('register'), registration_data(username='asiljon2'))
        self.assertEqual(PendingRegistration.objects.get().username, 'asiljon2')

        # Only the newest link works.
        self.client.post(link_in(mail.outbox[0], '/activate/'))
        self.assertFalse(User.objects.exists())
        self.client.post(link_in(mail.outbox[1], '/activate/'))
        self.assertEqual(User.objects.get().username, 'asiljon2')

    def test_invalid_whatsapp_number_is_rejected(self):
        response = self.client.post(reverse('register'), registration_data(whatsapp_number='call me'))
        self.assertContains(response, 'valid WhatsApp number')

    def test_email_failure_shows_error_and_keeps_nothing(self):
        with patch('users.views.send_mail', side_effect=OSError('SMTP down')),                 self.assertLogs('users.views', 'ERROR'):
            response = self.client.post(reverse('register'), registration_data())
        self.assertContains(response, 'could not send the verification email')
        self.assertFalse(PendingRegistration.objects.exists())


class ActivationTests(TestCase):
    def register_and_get_link(self, **overrides):
        self.client.post(reverse('register'), registration_data(**overrides))
        return link_in(mail.outbox[-1], '/activate/')

    def test_cannot_log_in_before_verifying(self):
        self.client.post(reverse('register'), registration_data())
        response = self.client.post(reverse('login'), {'username': 'asiljon', 'password': 'Str0ng-pass-123'})
        self.assertContains(response, 'verify your email')

    def test_opening_link_only_shows_confirm_page(self):
        response = self.client.get(self.register_and_get_link())
        self.assertContains(response, 'Verify and create my account')
        self.assertFalse(User.objects.exists())

    def test_confirming_creates_user_who_can_log_in(self):
        link = self.register_and_get_link()
        response = self.client.post(link)
        self.assertRedirects(response, reverse('login'))

        user = User.objects.get()
        self.assertTrue(user.is_active)
        self.assertEqual(user.email, 'asiljon.mamajonov_2029@gmail.com')
        self.assertEqual(user.profile.campus, 'naryn')
        self.assertEqual(user.profile.whatsapp_number, '+996555123456')
        self.assertFalse(PendingRegistration.objects.exists())

        response = self.client.post(reverse('login'), {'username': 'asiljon', 'password': 'Str0ng-pass-123'})
        self.assertRedirects(response, reverse('listings:index'))

    def test_link_works_only_once(self):
        link = self.register_and_get_link()
        self.client.post(link)
        response = self.client.post(link, follow=True)
        self.assertContains(response, 'invalid, has expired or has already been used')
        self.assertEqual(User.objects.count(), 1)

    def test_expired_link_is_rejected(self):
        link = self.register_and_get_link()
        PendingRegistration.objects.update(created_at=timezone.now() - timedelta(hours=49))
        response = self.client.post(link, follow=True)
        self.assertContains(response, 'has expired')
        self.assertFalse(User.objects.exists())

    def test_bad_token_is_rejected(self):
        response = self.client.get(reverse('activate', args=['bad-token']), follow=True)
        self.assertContains(response, 'invalid, has expired or has already been used')

    def test_username_taken_meanwhile(self):
        link = self.register_and_get_link()
        User.objects.create_user('Asiljon', 'someone.else@gmail.com', 'pw')
        response = self.client.post(link, follow=True)
        self.assertContains(response, 'was taken while you were verifying')
        self.assertEqual(User.objects.count(), 1)


class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('sam', 'sam_2029@gmail.com', 'Old-pass-123')

    def request_reset(self, email):
        return self.client.post(reverse('password_reset'), {'email': email})

    def test_reset_flow_changes_password(self):
        response = self.request_reset('SAM_2029@gmail.com')
        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertEqual(mail.outbox[0].to, ['sam_2029@gmail.com'])

        link = link_in(mail.outbox[0], '/password-reset/')
        response = self.client.get(link, follow=True)  # Django swaps the token for a session URL
        self.assertContains(response, 'Set a new password')
        set_password_url = response.redirect_chain[-1][0]

        response = self.client.post(set_password_url, {
            'new_password1': 'New-pass-456', 'new_password2': 'New-pass-456',
        })
        self.assertRedirects(response, reverse('password_reset_complete'))

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('New-pass-456'))
        response = self.client.post(reverse('login'), {'username': 'sam', 'password': 'New-pass-456'})
        self.assertRedirects(response, reverse('listings:index'))

        # The link can't be used a second time.
        response = self.client.get(link, follow=True)
        self.assertContains(response, 'Link not valid')

    def test_unknown_email_sends_nothing_but_looks_the_same(self):
        response = self.request_reset('nobody@gmail.com')
        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 0)

    def test_login_page_links_to_reset(self):
        self.assertContains(self.client.get(reverse('login')), reverse('password_reset'))


class ProfileTests(TestCase):
    def test_profile_update(self):
        user = User.objects.create_user('sam', 'sam@gmail.com', 'pw')
        self.client.force_login(user)
        response = self.client.post(reverse('profile'), {'campus': 'khorog', 'whatsapp_number': '+992 90 123 4567'})
        self.assertRedirects(response, reverse('profile'))
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.campus, 'khorog')
        self.assertEqual(user.profile.whatsapp_digits, '992901234567')

    def test_phone_normalization(self):
        self.assertEqual(normalize_phone_number('+996 (555) 12-34-56'), '+996555123456')
        self.assertEqual(normalize_phone_number('996555123456'), '+996555123456')


class TradeStatsTests(TestCase):
    """Sales and purchases on the profile page."""

    def setUp(self):
        from chat.models import send_purchase_request
        from listings.models import Listing
        self.Listing = Listing
        self.seller = User.objects.create_user('seller', 'seller@gmail.com', 'pw')
        self.buyer = User.objects.create_user('buyer', 'buyer@gmail.com', 'pw')
        for user in (self.seller, self.buyer):
            user.profile.campus = 'naryn'
            user.profile.whatsapp_number = '+996555000111'
            user.profile.save()
        self.lamp = Listing.objects.create(seller=self.seller, title='Lamp', description='x',
                                           category='furniture', price=800, campus='naryn')
        self.offer = send_purchase_request(self.buyer, [self.lamp])

    def mark(self, status, **extra):
        self.client.force_login(self.seller)
        self.client.post(reverse('listings:update_status', args=[self.lamp.pk]), {'status': status, **extra})
        self.lamp.refresh_from_db()

    def test_selling_through_the_offer_records_its_sender(self):
        self.client.force_login(self.seller)
        page = self.client.get(f'{self.lamp.get_absolute_url()}?offer={self.offer.pk}')
        self.assertEqual(page.context['offer_buyer'], self.buyer)
        self.assertContains(page, f'name="buyer" value="{self.buyer.pk}"')
        self.mark('sold', buyer=self.buyer.pk)
        self.assertEqual(self.lamp.buyer, self.buyer)
        self.assertEqual(self.lamp.sold_price, 800)
        self.assertIsNotNone(self.lamp.sold_at)
        self.assertContains(self.client.get(self.lamp.get_absolute_url()), 'Sold to buyer')
        self.mark('sold')  # saving the status again keeps the buyer
        self.assertEqual(self.lamp.buyer, self.buyer)

    def test_selling_directly_records_no_buyer(self):
        self.client.force_login(self.seller)
        page = self.client.get(self.lamp.get_absolute_url())
        self.assertIsNone(page.context['offer_buyer'])
        self.assertNotContains(page, 'name="buyer"')
        self.mark('sold')
        self.assertIsNone(self.lamp.buyer)

    def test_only_a_real_offer_for_this_listing_counts(self):
        from chat.models import send_message
        chat = self.offer.conversation
        text = send_message(chat, self.buyer, 'just a message')
        other = self.Listing.objects.create(seller=self.seller, title='Desk', description='x',
                                            category='furniture', price=100, campus='naryn')
        self.client.force_login(self.seller)
        for offer_id in [text.pk, 'abc', 99999]:
            page = self.client.get(f'{self.lamp.get_absolute_url()}?offer={offer_id}')
            self.assertIsNone(page.context['offer_buyer'])
        self.assertIsNone(self.client.get(f'{other.get_absolute_url()}?offer={self.offer.pk}').context['offer_buyer'])

    def test_buyer_must_be_someone_who_asked(self):
        stranger = User.objects.create_user('stranger', 'stranger@gmail.com', 'pw')
        self.mark('sold', buyer=stranger.pk)
        self.assertEqual(self.lamp.status, 'sold')
        self.assertIsNone(self.lamp.buyer)

    def test_putting_it_back_on_sale_clears_the_sale(self):
        self.mark('sold', buyer=self.buyer.pk)
        self.mark('available')
        self.assertIsNone(self.lamp.buyer)
        self.assertIsNone(self.lamp.sold_at)
        self.assertIsNone(self.lamp.sold_price)

    def test_profile_shows_spent_earned_and_bought_items_without_names(self):
        self.mark('sold', buyer=self.buyer.pk)
        self.client.force_login(self.buyer)
        page = self.client.get(reverse('profile'))
        stats = page.context['stats']
        self.assertEqual(stats['bought_count'], 1)
        self.assertEqual(stats['spent'], [('som', '800')])
        self.assertContains(page, 'Lamp')
        self.assertNotContains(page, 'seller@gmail.com')

        self.client.force_login(self.seller)
        stats = self.client.get(reverse('profile')).context['stats']
        self.assertEqual(stats['sold_count'], 1)
        self.assertEqual(stats['earned'], [('som', '800')])
        self.assertEqual(stats['net'], [('som', '800', True)])
        self.assertEqual(stats['charts'][0]['months'][-1]['earned_pct'], 100)

    def test_remove_photo(self):
        import shutil
        import tempfile
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        settings_override = override_settings(MEDIA_ROOT=media)
        settings_override.enable()
        self.addCleanup(settings_override.disable)
        self.buyer.profile.image = SimpleUploadedFile('me.gif', b'GIF89a')
        self.buyer.profile.save()
        self.client.force_login(self.buyer)
        self.client.post(reverse('profile'), {'campus': 'naryn', 'whatsapp_number': '+996555000111', 'remove_photo': 'on'})
        self.buyer.profile.refresh_from_db()
        self.assertFalse(self.buyer.profile.image)

    def test_invalid_edit_reopens_the_form(self):
        self.client.force_login(self.buyer)
        page = self.client.post(reverse('profile'), {'campus': 'naryn', 'whatsapp_number': 'abc'})
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'class="pf-edit "')
        self.buyer.profile.refresh_from_db()
        self.assertEqual(self.buyer.profile.whatsapp_number, '+996555000111')
