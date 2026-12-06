"""
utils/text_similarity.py
------------------------
OCR and selectable text similarity evaluation between document pages.

Why OCR/Text Similarity?
------------------------
Visual methods (pHash and A-KAZE) excel at capturing spatial layout, fonts, drawings,
and overall structure. However, two pages may look nearly identical while having different
account numbers, dates, or names (e.g. template invoices).

Text similarity provides a complementary analytical signal:
1. Token Jaccard Similarity: Measures shared word vocabulary regardless of word order.
2. Character Sequence Ratio (Levenshtein equivalent): Measures strict sequence match.
3. Combined Normalized Score: A 0-100% score indicating textual identity.
"""

import re
import difflib
from typing import Dict, Any, Set


def clean_text_tokens(raw_text: str) -> Set[str]:
    """
    Cleans and tokenizes text into lowercase alphanumeric words.
    Ignores punctuation and arbitrary whitespace.
    """
    if not raw_text:
        return set()
    cleaned = re.sub(r"[^\w\s]", " ", raw_text.lower())
    tokens = {t for t in cleaned.split() if len(t) > 1}
    return tokens


def compute_jaccard_similarity(tokens_a: Set[str], tokens_b: Set[str]) -> float:
    """
    Computes token Jaccard similarity: |A ∩ B| / |A ∪ B|.
    Returns float between 0.0 and 1.0.
    """
    if not tokens_a and not tokens_b:
        return 1.0
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = len(tokens_a & tokens_b)
    union = len(tokens_a | tokens_b)
    return round(intersection / union, 3) if union > 0 else 0.0


def compute_sequence_similarity(text_a: str, text_b: str, max_chars: int = 4000) -> float:
    """
    Computes normalized string sequence similarity ratio using difflib.SequenceMatcher.
    Capped at max_chars to ensure instantaneous computation.
    """
    if not text_a and not text_b:
        return 1.0
    if not text_a or not text_b:
        return 0.0
    clean_a = " ".join(text_a[:max_chars].split())
    clean_b = " ".join(text_b[:max_chars].split())
    matcher = difflib.SequenceMatcher(None, clean_a, clean_b)
    return round(matcher.ratio(), 3)


def evaluate_page_text_similarity(text_a: str, text_b: str) -> Dict[str, Any]:
    """
    Evaluates text similarity between two page strings.

    Returns:
    --------
    dict with:
        has_text (bool): True if both pages have readable text.
        token_count_a (int): Number of unique word tokens in page A.
        token_count_b (int): Number of unique word tokens in page B.
        jaccard_similarity (float): 0.0 - 1.0.
        sequence_similarity (float): 0.0 - 1.0.
        combined_text_score (float): 0.0 - 100.0%.
        verdict (str): 'IDENTICAL_TEXT', 'SIMILAR_TEXT', 'DIFFERENT_TEXT', or 'NO_TEXT'.
    """
    tokens_a = clean_text_tokens(text_a)
    tokens_b = clean_text_tokens(text_b)

    has_text = len(tokens_a) >= 5 and len(tokens_b) >= 5

    if not has_text:
        return {
            "has_text": False,
            "token_count_a": len(tokens_a),
            "token_count_b": len(tokens_b),
            "jaccard_similarity": 0.0,
            "sequence_similarity": 0.0,
            "combined_text_score": 0.0,
            "verdict": "NO_TEXT",
        }

    jaccard = compute_jaccard_similarity(tokens_a, tokens_b)
    seq = compute_sequence_similarity(text_a, text_b)

    # 40% Jaccard + 60% Sequence Ratio
    combined_ratio = (0.40 * jaccard) + (0.60 * seq)
    score_pct = round(combined_ratio * 100.0, 1)

    if score_pct >= 95.0:
        verdict = "IDENTICAL_TEXT"
    elif score_pct >= 75.0:
        verdict = "SIMILAR_TEXT"
    else:
        verdict = "DIFFERENT_TEXT"

    return {
        "has_text": True,
        "token_count_a": len(tokens_a),
        "token_count_b": len(tokens_b),
        "jaccard_similarity": jaccard,
        "sequence_similarity": seq,
        "combined_text_score": score_pct,
        "verdict": verdict,
    }

