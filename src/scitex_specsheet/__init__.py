"""scitex-specsheet: verify that a sheet quotes a specification faithfully."""

from .verify import validate, why_not

__version__ = "0.1.0"
__all__ = ["verify_quotes", "verify_sheet", "why_not"]


def verify_sheet(sheet, originals, start=""):
    """Both ways: nothing missing from and nothing added to the specification."""
    return validate("sheet", sheet, originals, start)


def verify_quotes(sheet, originals, start=""):
    """One way: each quoted cell stands in the original as whole sentences."""
    return validate("quotes", sheet, originals, start)
