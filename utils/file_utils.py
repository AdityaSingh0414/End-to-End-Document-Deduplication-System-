"""Validate uploaded PDFs, normalize filenames, and locate stored source documents."""

import os
import re
from typing import Tuple, Optional
from config.settings import UPLOADS_DIR, ASSETS_DIR


def sanitize_filename(filename: str) -> str:
    """Sanitizes user filename to prevent path traversal and special characters."""
    clean = os.path.basename(filename)
    clean = re.sub(r"[^a-zA-Z0-9_.-]", "_", clean)
    if not clean.lower().endswith(".pdf"):
        clean += ".pdf"
    return clean


def resolve_pdf_path(
    file_path: Optional[str],
    session_id: Optional[int] = None,
    filename: Optional[str] = None,
) -> Optional[str]:
    """
    Resolves a PDF file path even if the project folder was moved or renamed.
    Checks:
      1. Stored path directly
      2. data/uploads/<session_id>/<filename>
      3. assets/<filename>
    Returns the first existing path, or None if unavailable.
    """
    if file_path and os.path.exists(file_path):
        return file_path
    if session_id is not None and filename:
        candidate = os.path.join(UPLOADS_DIR, str(session_id), filename)
        if os.path.exists(candidate):
            return candidate
    if filename:
        asset_candidate = os.path.join(ASSETS_DIR, filename)
        if os.path.exists(asset_candidate):
            return asset_candidate
    return None


def is_valid_pdf(file_bytes: bytes) -> Tuple[bool, str]:
    """Validates that a file's byte stream is a real, non-empty PDF."""
    if not file_bytes or len(file_bytes) < 8:
        return False, "File is empty or too small."
    if not file_bytes.startswith(b"%PDF-"):
        return False, "File does not start with valid PDF magic bytes (%PDF-)."
    return True, "Valid PDF"


def format_file_size(size_bytes: int) -> str:
    """Formats bytes into human readable string (KB, MB, GB)."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.2f} MB"
    else:
        return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"
