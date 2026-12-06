"""Read PDF metadata, render selected pages in memory, and extract selectable page text."""

import io
import fitz  # PyMuPDF
import numpy as np
from PIL import Image
from typing import Tuple


def get_page_count(pdf_path: str) -> int:
    """Returns the total number of pages in the PDF document without rendering."""
    doc = fitz.open(str(pdf_path))
    try:
        return len(doc)
    finally:
        doc.close()


def render_page(pdf_path: str, page_number: int, dpi: int = 150) -> Tuple[Image.Image, np.ndarray]:
    """
    Renders page_number (1-based) of pdf_path to an in-memory image.
    Returns (PIL.Image, cv2 grayscale ndarray).
    Nothing written to disk.
    """
    doc = fitz.open(str(pdf_path))
    try:
        if page_number < 1 or page_number > len(doc):
            raise IndexError(f"Page number {page_number} out of range (1..{len(doc)})")
        page = doc.load_page(page_number - 1)
        pix = page.get_pixmap(matrix=fitz.Matrix(dpi / 72.0, dpi / 72.0))
        png_bytes = pix.tobytes("png")
    finally:
        doc.close()

    pil_img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    gray_arr = np.array(pil_img.convert("L"))
    return pil_img, gray_arr


def render_page_bytes(pdf_path: str, page_number: int, dpi: int = 150, quality: int = 85) -> bytes:
    """
    Renders page_number directly to JPEG bytes for dynamic display in UI.
    Never cached or written to disk.
    """
    pil_img, _ = render_page(pdf_path, page_number, dpi)
    buf = io.BytesIO()
    pil_img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def extract_page_text(pdf_path: str, page_number: int) -> str:
    """
    Extracts selectable text directly from the PDF page using PyMuPDF.
    Fast and requires zero external OCR binary.
    """
    doc = fitz.open(str(pdf_path))
    try:
        if page_number < 1 or page_number > len(doc):
            return ""
        page = doc.load_page(page_number - 1)
        return page.get_text("text").strip()
    except Exception:
        return ""
    finally:
        doc.close()
