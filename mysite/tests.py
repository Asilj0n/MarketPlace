import logging
import sys

from django.test import RequestFactory, SimpleTestCase, override_settings

from .logs import SafeFormatter


class SafeFormatterTests(SimpleTestCase):
    def log_text(self, error, message='Internal Server Error: %s', args=('/register/',), request=None):
        try:
            raise error
        except Exception:
            record = logging.LogRecord('django.request', logging.ERROR, __file__, 1, message, args, sys.exc_info())
        if request is not None:
            record.request = request
        return SafeFormatter('%(levelname)s %(name)s: %(message)s').format(record)

    def test_keeps_the_full_traceback(self):
        text = self.log_text(RuntimeError('relation "listings_listing" does not exist'))
        self.assertIn('Traceback (most recent call last):', text)
        self.assertIn('in log_text', text)
        self.assertIn('RuntimeError: relation "listings_listing" does not exist', text)

    def test_hides_form_data(self):
        request = RequestFactory().post('/register/?q=secret+search', {'password1': 'Str0ng-pass-123', 'bio': "it's\nme"})
        request.POST  # Django has read the form
        error = ValueError("bad values: 'Str0ng-pass-123', %r, secret search" % "it's\nme")
        text = self.log_text(error, request=request)
        self.assertIn('ValueError: bad values', text)
        for private in ('Str0ng-pass-123', "it's", 'secret search'):
            self.assertNotIn(private, text)

    @override_settings(SECRET_KEY='the-secret-key', EMAIL_HOST_PASSWORD='mail-password')
    def test_hides_secrets_emails_and_database_details(self):
        error = ValueError('the-secret-key mail-password sam@gmail.com\nDETAIL:  Key (username)=(sam99) already exists.')
        text = self.log_text(error, 'Could not email %s', ('kim@gmail.com',))
        for private in ('the-secret-key', 'mail-password', 'sam@gmail.com', 'kim@gmail.com', 'sam99'):
            self.assertNotIn(private, text)

    def test_hides_link_tokens(self):
        for path, token in (('/activate/abc123xyz/', 'abc123xyz'), ('/password-reset/MQ/tok-456/', 'tok-456')):
            self.assertNotIn(token, self.log_text(ValueError('x'), args=(path,)))
