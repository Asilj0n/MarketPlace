import os

from django.contrib.staticfiles import finders
from django.contrib.staticfiles.storage import StaticFilesStorage


class VersionedStaticFilesStorage(StaticFilesStorage):
    """Adds ?v=<last modified time> to every {% static %} URL.

    Browsers keep CSS and JS files in their cache, so without this they can keep showing an
    old style.css after it changes. The version changes whenever the file is saved, which
    makes the browser download the new copy.
    """

    def url(self, name):
        url = super().url(name)
        path = finders.find(name)
        if isinstance(path, str) and os.path.exists(path):
            url += f'?v={int(os.path.getmtime(path))}'
        return url
