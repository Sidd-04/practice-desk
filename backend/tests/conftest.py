import io
import os
import sys
from pathlib import Path

import fitz
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def make_pdf_bytes(pages_text: list[str]) -> bytes:
    """Create a multi-page selectable-text PDF in memory using PyMuPDF."""
    doc = fitz.open()
    for text in pages_text:
        page = doc.new_page(width=595, height=842)
        y = 50
        for line in text.splitlines():
            page.insert_text((50, y), line, fontsize=10)
            y += 14
            if y > 790:
                break
    buf = doc.tobytes()
    doc.close()
    return buf
