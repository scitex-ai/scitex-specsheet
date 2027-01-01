"""PyMuPDF is optional: only work on PDF files needs it."""

from importlib import import_module


def load_pymupdf():
    try:
        return import_module("pymupdf")
    except ImportError as error:
        raise ValueError(
            "PDF files need PyMuPDF. Run: python -m pip install 'scitex-specsheet[pdf]'"
        ) from error
