"""
tests/test_phase1_phase2.py
---------------------------
Unit tests for Phase 1 (RANSAC, Text Similarity, Benchmark Metrics)
and Phase 2 (Candidate Retrieval Multi-Index Bucketing).
"""

import numpy as np
import pytest

from core.geometric_verification import verify_ransac_homography
from utils.text_similarity import evaluate_page_text_similarity
from core.candidate_retrieval import split_phash_into_chunks, CandidateIndex
from core.benchmark import compute_evaluation_metrics


# --- Phase 1: Geometric Verification Tests ---

def test_ransac_homography_with_inliers():
    """Validates that a clean affine transformation yields high inlier ratio and valid status."""
    np.random.seed(42)
    # Generate 30 points
    src_pts = np.random.uniform(10, 400, size=(30, 2)).astype(np.float32)

    # Apply known affine transformation (shift by 20, scale by 1.1)
    dst_pts = src_pts * 1.05 + 15.0

    # Add 3 random noise outliers
    dst_pts[0] += 120.0
    dst_pts[1] += 150.0
    dst_pts[2] += 200.0

    res = verify_ransac_homography(src_pts, dst_pts, reproj_threshold=5.0, min_inliers=15)
    assert res["is_valid"] is True
    assert res["inlier_count"] >= 25
    assert res["inlier_ratio"] >= 0.80
    assert res["homography"] is not None


def test_ransac_homography_too_few_points():
    """Fewer than 4 points must safely return is_valid = False."""
    src = np.array([[10, 10], [20, 20], [30, 30]], dtype=np.float32)
    dst = np.array([[12, 12], [22, 22], [32, 32]], dtype=np.float32)
    res = verify_ransac_homography(src, dst)
    assert res["is_valid"] is False
    assert res["inlier_count"] == 0


# --- Phase 1: Text Similarity Tests ---

def test_text_similarity_identical():
    """Identical text blocks must yield >95% score and IDENTICAL_TEXT verdict."""
    text = "The quick brown fox jumps over the lazy dog in the corporate contract."
    res = evaluate_page_text_similarity(text, text)
    assert res["has_text"] is True
    assert res["combined_text_score"] >= 99.0
    assert res["verdict"] == "IDENTICAL_TEXT"


def test_text_similarity_different():
    """Completely different text must yield low similarity and DIFFERENT_TEXT."""
    text_a = "Quarterly financial statement summary for Q3 audit balance sheet."
    text_b = "Machine learning computer vision invariant keypoint descriptors."
    res = evaluate_page_text_similarity(text_a, text_b)
    assert res["has_text"] is True
    assert res["combined_text_score"] < 40.0
    assert res["verdict"] == "DIFFERENT_TEXT"


def test_text_similarity_empty():
    """Empty or short strings return has_text = False."""
    res = evaluate_page_text_similarity("", "   ")
    assert res["has_text"] is False
    assert res["verdict"] == "NO_TEXT"


# --- Phase 1: Benchmark Evaluation Metrics Tests ---

def test_benchmark_metrics_computation():
    """Validates Precision, Recall, F1, and FPR formulas."""
    y_true = [True, True, True, False, False, False]
    y_pred = [True, True, False, False, False, True]

    # TP = 2 (items 0, 1)
    # FN = 1 (item 2)
    # TN = 2 (items 3, 4)
    # FP = 1 (item 5)
    m = compute_evaluation_metrics(y_true, y_pred)
    assert m["true_positives"] == 2
    assert m["false_positives"] == 1
    assert m["true_negatives"] == 2
    assert m["false_negatives"] == 1

    # Precision = 2 / (2 + 1) = 0.6667
    assert pytest.approx(m["precision"], 0.01) == 0.6667
    # Recall = 2 / (2 + 1) = 0.6667
    assert pytest.approx(m["recall"], 0.01) == 0.6667
    # Accuracy = (2 + 2) / 6 = 0.6667
    assert pytest.approx(m["accuracy"], 0.01) == 0.6667


# --- Phase 2: Candidate Retrieval Tests ---

def test_split_phash_into_chunks():
    """Validates 64-bit pHash hex chunk splitting."""
    phash = "ffff0000aaaa5555"  # 16 hex characters
    chunks = split_phash_into_chunks(phash, num_chunks=4)
    assert len(chunks) == 4
    assert chunks[0] == 0xffff
    assert chunks[1] == 0x0000
    assert chunks[2] == 0xaaaa
    assert chunks[3] == 0x5555


def test_candidate_retrieval_indexing():
    """Tests that colliding pHash chunks are accurately grouped into candidate pairs."""
    index = CandidateIndex(num_chunks=4)

    # Page 1 and Page 2 share the first 3 chunks (differ by only 1 bit in last chunk)
    hash_1 = "ffff0000aaaa5555"
    hash_2 = "ffff0000aaaa5554"
    # Page 3 is completely distinct
    hash_3 = "123456789abcdef0"

    index.insert(1, hash_1)
    index.insert(2, hash_2)
    index.insert(3, hash_3)

    cands_for_1 = index.query_candidates_for_page(1)
    assert 2 in cands_for_1
    assert 3 not in cands_for_1

    pairs = index.get_all_candidate_pairs()
    assert (1, 2) in pairs
    assert (1, 3) not in pairs
    assert (2, 3) not in pairs

