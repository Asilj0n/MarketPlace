from django.apps import AppConfig
from django.conf import settings
from django.utils.autoreload import autoreload_started


def watch_env_file(sender, **kwargs):
    # settings.py reads .env only at startup, so restart the dev server when it changes.
    sender.extra_files.add(settings.BASE_DIR / '.env')


class UsersConfig(AppConfig):
    name = 'users'

    def ready(self):
        import users.signals
        autoreload_started.connect(watch_env_file)
