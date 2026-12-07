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
