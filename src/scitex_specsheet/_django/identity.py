"""Who is using the screen, as the other SciTeX apps tell it."""

import getpass
import subprocess


def display_name(request, folder):
    """The signed-in account when hosted; alone, git's user.name (as Writer signs), else the account.

    A reader on another machine is not the owner of this one: no name, so it is typed.
    """
    user = getattr(request, "user", None)
    if getattr(user, "is_authenticated", False):
        return (getattr(user, "get_full_name", str)() or "").strip() or user.get_username()
    if request.META.get("REMOTE_ADDR") not in ("127.0.0.1", "::1"):
        return ""
    try:
        found = subprocess.run(["git", "-C", str(folder), "config", "user.name"], capture_output=True, text=True, timeout=5)
        if found.stdout.strip():
            return found.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        return getpass.getuser()
    except (OSError, KeyError):
        return ""
