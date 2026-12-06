"""Re-export reusable hashing, text-comparison, and file-handling helpers."""

from .hashing import compute_phash, hamming_distance, phash_similarity_percentage
from .file_utils import sanitize_filename, resolve_pdf_path, is_valid_pdf, format_file_size
from .text_similarity import evaluate_page_text_similarity

__all__ = [
    "compute_phash",
    "hamming_distance",
    "phash_similarity_percentage",
    "sanitize_filename",
    "resolve_pdf_path",
    "is_valid_pdf",
    "format_file_size",
    "evaluate_page_text_similarity",
]
