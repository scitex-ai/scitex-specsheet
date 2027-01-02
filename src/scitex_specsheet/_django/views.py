"""Read sheets on screen, and check one against its originals."""

import json
import mimetypes
import re
import tempfile
from pathlib import Path
from urllib.parse import quote

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, HttpResponseForbidden, JsonResponse, StreamingHttpResponse
from django.shortcuts import render
from django.utils.translation import gettext
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from scitex_sdk.app.embed import mount_prefix
from scitex_sdk.app.i18n import localized
from scitex_sdk.ui.branding import shell_context

from .. import __version__, library
from ..verify import validate
from .identity import display_name

SHEETS = {".html", ".pdf"}
ORIGINALS = {".pdf", ".md"}
LIMIT = 30 * 1024 * 1024
# The page fills the main pane only.
SHELL_PANES = {"ai": "unused", "files": "unused", "viewer": "unused"}


def _save(upload, folder, allowed):
    suffix = Path(upload.name).suffix.lower()
    if suffix not in allowed:
        raise ValueError(f"{upload.name}: choose one of {', '.join(sorted(allowed))}")
    if upload.size > LIMIT:
        raise ValueError(f"{upload.name}: larger than 30 MB")
    folder.mkdir()
    path = folder / Path(upload.name).name
    path.write_bytes(upload.read())
    return path


def check_uploads(sheet, originals, quotes_only=False):
    """Verify uploaded files in a temporary folder; nothing is kept."""
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        ours = _save(sheet, folder / "sheet", SHEETS)
        theirs = [_save(f, folder / str(n), ORIGINALS) for n, f in enumerate(originals, 1)]
        return validate("quotes" if quotes_only else "sheet", ours, theirs, keep=False)


@csrf_protect
@localized()
def check(request):
    context = {}
    extra = {"standalone": _local_only(), **shell_context("Specsheet", panes=SHELL_PANES), "version": __version__, "stx_mount": mount_prefix(request)}
    if request.method == "POST":
        sheet = request.FILES.get("sheet")
        originals = request.FILES.getlist("originals")
        try:
            if not (sheet and originals):
                raise ValueError(gettext("choose the sheet and at least one original"))
            record = check_uploads(sheet, originals, "quotes_only" in request.POST)
            context = {"record": record, "name": sheet.name, "passed": record["result"] == "PASS"}
        except (ValueError, KeyError, OSError, RuntimeError) as error:
            context = {"error": gettext("Not examined: %s") % error}
    return render(request, "scitex_specsheet/check.html", {**extra, **context})


def _local_only():
    # A sheet is a page with its own script. Showing one is safe for files of the
    # person at this machine; a shared host needs isolation that does not exist yet.
    return getattr(settings, "SCITEX_APP_MODE", "") == "standalone"


@localized()
def index(request):
    """The list of sheets, and the chosen one as it is."""
    if not _local_only():
        return HttpResponseForbidden("Specsheet reads local folders; hosted use is not supported yet.")
    found = library.sheets()
    chosen = request.GET.get("sheet", "")
    if chosen not in {s["folder"] for s in found}:
        chosen = found[0]["folder"] if found else ""
    sheet_url = "reading/index.html" if chosen == "." else f"s/{quote(chosen)}/index.html"
    return render(request, "scitex_specsheet/index.html", {
        **shell_context("Specsheet", panes=SHELL_PANES),
        "version": __version__,
        "sheets": found,
        "chosen": chosen,
        "sheet_url": sheet_url,
        "standalone": True,
        "root": str(library.root()),
    })


def _part(path, start, length):
    with path.open("rb") as handle:
        handle.seek(start)
        while length > 0:
            block = handle.read(min(length, 1 << 16))
            if not block:
                return
            length -= len(block)
            yield block


@xframe_options_sameorigin
def sheet_file(request, folder, name):
    """One sheet's page or asset, with byte ranges so that videos can seek."""
    path = library.file_of(folder, name) if _local_only() else None
    if path is None:
        raise Http404("not part of a sheet")
    size = path.stat().st_size
    wanted = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("Range", ""))
    if not wanted or not any(wanted.groups()):
        response = FileResponse(path.open("rb"))
        response["Accept-Ranges"] = "bytes"
        return response
    first, last = wanted.groups()
    start = int(first) if first else max(size - int(last), 0)
    end = min(int(last), size - 1) if first and last else size - 1
    if start > end:
        return HttpResponse(status=416, headers={"Content-Range": f"bytes */{size}"})
    response = StreamingHttpResponse(_part(path, start, end - start + 1), status=206)
    response["Content-Type"] = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    response["Content-Range"] = f"bytes {start}-{end}/{size}"
    response["Content-Length"] = str(end - start + 1)
    response["Accept-Ranges"] = "bytes"
    return response


def me(request, folder):
    """The name the sheet's name box starts with."""
    if not _local_only() or library.file_of(folder, "index.html") is None:
        raise Http404("not a sheet")
    response = JsonResponse({"name": display_name(request, library.root())})
    response["Cache-Control"] = "no-store"
    return response


def _same_site(request):
    origin = request.headers.get("Origin")
    return (origin is None or origin == f"{request.scheme}://{request.get_host()}") and request.content_type == "application/json"


@csrf_exempt  # the sheet posts JSON without a token; the origin is checked instead
def notes(request, folder):
    """Memos and marks of one sheet, in the form the sheet's own script uses."""
    page = library.file_of(folder, "index.html") if _local_only() else None
    if page is None:
        raise Http404("not a sheet")
    if request.method == "GET":
        try:
            records = library.notes(
                page.parent,
                request.GET.get("scope", ""),
                across_films=request.GET.get("rows") == "1",
            )
        except (OSError, ValueError) as error:
            return JsonResponse({"error": str(error)}, status=409)
        return JsonResponse(records, safe=False)
    if request.method != "POST" or not _same_site(request) or len(request.body) > 1 << 20:
        return HttpResponseForbidden("refused")
    try:
        sent = json.loads(request.body)
        scope, item = sent["scope"], sent["item"]
        delivery = sent.get("delivery")
        if delivery is not None and (
            not isinstance(delivery, str) or not 1 <= len(delivery) <= 128
        ):
            raise ValueError
        if not isinstance(scope, str) or not isinstance(item, dict):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        return HttpResponse(status=400)
    try:
        library.add_note(page.parent, scope, item, delivery=delivery)
    except OSError:
        return JsonResponse({"error": "The shared records are unavailable."}, status=503)
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=409)
    return JsonResponse({"ok": True})
