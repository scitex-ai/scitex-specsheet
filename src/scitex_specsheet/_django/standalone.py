"""Serve the screen from this machine, with this app's own routes and nothing else.

The shared standalone launcher also mounts assistant and project services.
None of them is wanted when another machine may connect, so settings are made
here: the shell's templates and static files, and the urls of this app.
"""

import errno
import os
import secrets
from pathlib import Path

LOCAL = "127.0.0.1"

from . import key


def settings_for(host, clients):
    import scitex_sdk.app
    from scitex_sdk.app.i18n import i18n_settings

    shell_static = Path(scitex_sdk.app.__file__).parent / "_standalone_static"
    return dict(
        DEBUG=False,
        SECRET_KEY=secrets.token_urlsafe(50),
        SCITEX_APP_MODE="standalone",
        SPECSHEET_CLIENTS=tuple(clients),
        ALLOWED_HOSTS=sorted({LOCAL, "localhost", host}),
        ROOT_URLCONF="scitex_specsheet._django.urls_serve",
        SPECSHEET_KEY=key.load(),
        # Request lines can carry the key once: keep them out of the logs.
        LOGGING={
            "version": 1,
            "disable_existing_loggers": False,
            "loggers": {"django.server": {"handlers": [], "propagate": False}},
        },
        INSTALLED_APPS=[
            "django.contrib.staticfiles",
            "scitex_sdk.app",
            "scitex_specsheet._django",
            "scitex_sdk.ui",
        ],
        MIDDLEWARE=[
            "scitex_specsheet._django.access.OnlyNamedClients",
            "django.middleware.csrf.CsrfViewMiddleware",
        ],
        TEMPLATES=[
            {
                "BACKEND": "django.template.backends.django.DjangoTemplates",
                "APP_DIRS": True,
                "OPTIONS": {
                    "context_processors": ["django.template.context_processors.request"]
                },
            }
        ],
        STATIC_URL="/static/",
        STATICFILES_DIRS=[str(shell_static)] if shell_static.is_dir() else [],
        DATABASES={},
        **i18n_settings(),
    )


def serve(port=8052, folder=None, host=LOCAL, clients=()):
    """Serve the sheets under *folder*. Another machine needs *host* and *clients*."""
    if host in ("0.0.0.0", "::", "[::]", ""):
        raise ValueError("Use --host 127.0.0.1 or give one specific local address with --host.")
    if host != LOCAL and not clients:
        raise ValueError("For this --host, give each allowed client address with --client.")
    import django
    from django.conf import settings

    # The folder given here is the one served, whatever the environment says.
    if folder is not None:
        os.environ["SCITEX_SPECSHEET_ROOT"] = str(Path(folder).expanduser().resolve())
    settings.configure(**settings_for(host, clients))
    django.setup()
    from django.core.management import CommandError, call_command
    from django.core.management.commands.runserver import Command as Runserver
    from django.core.servers.basehttp import WSGIServer

    class SpecSheetServer(WSGIServer):
        def server_bind(self):
            try:
                super().server_bind()
            except OSError as error:
                if error.errno in (errno.EACCES, errno.EADDRINUSE):
                    advice = "Choose an available port with --port, for example --port 8053."
                else:
                    advice = "Use --host 127.0.0.1 or an address assigned to this machine."
                raise ValueError(f"Could not listen on {host}:{port}. {error.strerror}. {advice}") from error

    command = Runserver()
    command.server_cls = SpecSheetServer
    try:
        call_command(
            command, f"{host}:{port}", use_reloader=False
        )
    except CommandError as error:
        raise ValueError(
            f"{error} Give --host a local address such as 127.0.0.1 and --port a port number."
        ) from error
