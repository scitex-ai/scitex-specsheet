"""Answer only this machine and the addresses named at start-up."""

import hmac

from django.conf import settings
from django.http import HttpResponseForbidden, HttpResponseRedirect

LOOPBACK = {"127.0.0.1", "::1"}


def _same(a, b) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


class OnlyNamedClients:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        allowed = LOOPBACK | set(getattr(settings, "SPECSHEET_CLIENTS", ()))
        if request.META.get("REMOTE_ADDR") not in allowed:
            return HttpResponseForbidden("This screen answers only its owner's machines.")
        # Refuse a foreign host name on reads too (a web page rebinding its name here).
        request.get_host()
        key = getattr(settings, "SPECSHEET_KEY", "")
        if key:
            offered = request.GET.get("key")
            if offered is not None and _same(offered, key):
                # Trade the key in the address for a cookie, and drop it from the address.
                response = HttpResponseRedirect(request.path)
                response.set_cookie("specsheet_key", key, httponly=True, samesite="Strict", max_age=30 * 86400)
                return response
            if not _same(request.COOKIES.get("specsheet_key", ""), key):
                return HttpResponseForbidden("Open this screen once with its key link.")
        return self.get_response(request)
