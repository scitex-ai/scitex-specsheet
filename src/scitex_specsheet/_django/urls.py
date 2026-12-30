from django.urls import path, re_path

from . import views

app_name = "scitex_specsheet"
urlpatterns = [
    path("", views.index, name="index"),
    path("check/", views.check, name="check"),
    path("reading/api/me", views.me, {"folder": "."}),
    path("reading/api/notes", views.notes, {"folder": "."}),
    re_path(
        r"^reading/(?P<name>index\.html|src/.+)$", views.sheet_file, {"folder": "."}
    ),
    re_path(r"^s/(?P<folder>.+?)/api/me$", views.me, name="me"),
    re_path(r"^s/(?P<folder>.+?)/api/notes$", views.notes, name="notes"),
    re_path(
        r"^s/(?P<folder>.+?)/(?P<name>index\.html|src/.+)$",
        views.sheet_file,
        name="sheet",
    ),
]
