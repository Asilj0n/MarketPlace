import logging
import re

from django.conf import settings

HIDDEN = '[hidden]'
EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
# The secret part of the links in verification and password reset emails.
LINK_TOKEN = re.compile(r'(/activate/|/password-reset/[^/\s]+/)[^/\s]+')
# PostgreSQL repeats the values it refused: "DETAIL:  Key (email)=(...) already exists."
DATABASE_DETAIL = re.compile(r'^(\s*DETAIL:).*$', re.MULTILINE)
SHORTEST_VALUE = 4  # hiding shorter form values would also hide line numbers and ordinary words


class SafeFormatter(logging.Formatter):
    """Writes the full traceback, but hides secrets, email addresses, link tokens and form data.

    Tracebacks don't show variables, but the error message at the end can quote what someone typed.
    """

    def format(self, record):
        text = super().format(record)
        for value in self.private_values(record):
            text = text.replace(value, HIDDEN)
        text = LINK_TOKEN.sub(r'\1' + HIDDEN, text)
        text = DATABASE_DETAIL.sub(r'\1 ' + HIDDEN, text)
        return EMAIL.sub(HIDDEN, text)

    def private_values(self, record):
        values = {
            settings.SECRET_KEY,
            settings.EMAIL_HOST_PASSWORD,
            getattr(settings, 'DATABASE_URL', ''),
            str(settings.DATABASES['default'].get('PASSWORD') or ''),
        }
        request = getattr(record, 'request', None)
        # _post only exists once Django has read the form; reading it here could fail again.
        for data in (getattr(request, '_post', None), getattr(request, 'GET', None)):
            for _, submitted in (data.lists() if data else ()):
                for value in submitted:
                    # Error messages may show the value as typed, trimmed, or with escapes (repr).
                    values.update((value, value.strip(), repr(value)[1:-1]))
        # Longest first, so a short value can't break up a longer one before it is hidden.
        return sorted((v for v in values if len(v) >= SHORTEST_VALUE), key=len, reverse=True)
