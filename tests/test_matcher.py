"""Check the matcher's direct pHash decisions and similarity/confidence labels."""

from config.settings import DedupConfig
from core.matcher import (
    compare_pages,
    calculate_similarity_and_confidence,
)


def test_matcher_phash_definite_duplicate():
    config = DedupConfig(phash_duplicate_threshold=10, phash_reject_threshold=22)
    # Identical hashes
    page_a = {"phash": "0000000000000000"}
    page_b = {"phash": "0000000000000000"}

    result = compare_pages(page_a, page_b, config=config)
    assert result["is_duplicate"] is True
    assert result["match_stage"] == "pHash"
    assert result["phash_distance"] == 0
    assert result["similarity_score"] == 100.0
    assert result["confidence"] == "VERY HIGH"
    assert len(result["explanation"]) > 0


def test_matcher_phash_definite_unique():
    config = DedupConfig(phash_duplicate_threshold=10, phash_reject_threshold=22)
    # Completely opposing hashes (Hamming distance 64 > 22)
    page_a = {"phash": "0000000000000000"}
    page_b = {"phash": "ffffffffffffffff"}

    result = compare_pages(page_a, page_b, config=config)
    assert result["is_duplicate"] is False
    assert result["match_stage"] == "None"
    assert result["phash_distance"] == 64


def test_matcher_similarity_and_confidence():
    sim, conf = calculate_similarity_and_confidence(0, 0, "pHash")
    assert sim == 100.0
    assert conf == "VERY HIGH"

    sim_med, conf_med = calculate_similarity_and_confidence(14, 40, "A-KAZE")
    assert 60.0 <= sim_med <= 98.5
    assert conf_med in ["HIGH", "MEDIUM"]
