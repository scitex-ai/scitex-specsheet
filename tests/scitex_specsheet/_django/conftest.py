"""Settings as the standalone launcher makes them."""

import os

os.environ.setdefault("SCITEX_ALLOWED_HOSTS", "testserver")

from scitex_sdk.app._standalone import _configure_django

_configure_django("scitex_specsheet._django")

import django

django.setup()
