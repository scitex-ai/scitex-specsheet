"""The optional local image beside the sheet credit."""

from html import escape

from ..storage import english_name
from ._case import require
from ._media import check_picture


def check_credit_icon(case, src):
    if "credit_icon" not in case:
        return
    name = case["credit_icon"]
    require(
        english_name(name) and name.endswith((".png", ".svg")),
        "credit_icon: use a PNG or SVG filename inside src/",
    )
    path = src / name
    require(
        path.is_file() and not path.is_symlink(),
        f"credit_icon: missing or linked: {name}",
    )
    check_picture(path, name)


def credit_image(case):
    name = case.get("credit_icon")
    if not name:
        return ""
    return f'<img src="src/{escape(name)}" width="16" height="16" alt="">'
