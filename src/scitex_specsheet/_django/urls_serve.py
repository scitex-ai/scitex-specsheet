"""Routes for serving alone: the app's pages, and static files behind the same checks."""

from django.contrib.staticfiles.views import serve
from django.urls import re_path

from .urls import urlpatterns as app_patterns

urlpatterns = [re_path(r"^static/(?P<path>.*)$", serve, {"insecure": True}), *app_patterns]
