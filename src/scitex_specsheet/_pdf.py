"""PyMuPDF is optional: only work on PDF files needs it."""


def load_pymupdf():
    try:
        import pymupdf
    except ImportError as error:
        raise ValueError(
            "PDF files need PyMuPDF. Run: python -m pip install 'scitex-specsheet[pdf]'"
        ) from error
    return pymupdf
