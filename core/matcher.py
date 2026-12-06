"""Compare two page fingerprints using fast pHash checks and deeper A-KAZE verification."""

import cv2
import numpy as np
from typing import Tuple, Dict, Any, List
from utils.hashing import hamming_distance
from utils.text_similarity import evaluate_page_text_similarity
from core.geometric_verification import verify_ransac_homography
from config.settings import DedupConfig, DEFAULT_CONFIG


def _descriptor_count(descriptors, shape: Tuple[int, int]) -> int:
    """Returns the number of descriptor rows for bytes or ndarray descriptors."""
    if descriptors is None:
        return 0
    if isinstance(descriptors, np.ndarray):
        return int(descriptors.shape[0]) if descriptors.ndim == 2 else 0
    try:
        rows = int(shape[0]) if shape else 0
    except (TypeError, IndexError, ValueError):
        rows = 0
    if rows > 0 and len(descriptors) > 0:
        return rows
    return 0


def _to_descriptor_array(descriptors, shape: Tuple[int, int]) -> np.ndarray:
    """Normalises descriptor payloads (raw bytes from SQLite, or ndarray) to a 2D array."""
    if isinstance(descriptors, np.ndarray):
        return descriptors
    rows, cols = int(shape[0]), int(shape[1])
    return np.frombuffer(descriptors, dtype=np.uint8).reshape(rows, cols)


def _match_akaze_and_verify(
    des1_bytes,
    shape1: Tuple[int, int],
    des2_bytes,
    shape2: Tuple[int, int],
    lowe_ratio: float = 0.60,
    pts1: np.ndarray = None,
    pts2: np.ndarray = None,
) -> Tuple[int, int, bool]:
    """
    Matches A-KAZE descriptors using BFMatcher + Lowe's ratio test, then verifies
    geometric alignment via RANSAC homography when keypoint coordinates are present.
    Returns (good_matches_count, ransac_inliers, ransac_passed).
    """
    if _descriptor_count(des1_bytes, shape1) < 15 or _descriptor_count(des2_bytes, shape2) < 15:
        return 0, 0, True

    try:
        d1 = _to_descriptor_array(des1_bytes, shape1)
        d2 = _to_descriptor_array(des2_bytes, shape2)

        bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
        raw_matches = bf.knnMatch(d1, d2, k=2)

        good_dmatches = [
            m_tuple[0]
            for m_tuple in raw_matches
            if len(m_tuple) == 2 and m_tuple[0].distance < lowe_ratio * m_tuple[1].distance
        ]
        good_count = len(good_dmatches)

        if pts1 is not None and pts2 is not None and good_count >= 4:
            src_pts = np.asarray([pts1[m.queryIdx] for m in good_dmatches], dtype=np.float32)
            dst_pts = np.asarray([pts2[m.trainIdx] for m in good_dmatches], dtype=np.float32)
            ransac = verify_ransac_homography(src_pts, dst_pts, min_inliers=12)
            return good_count, ransac.get("inlier_count", 0), bool(ransac.get("is_valid", False))

        return good_count, 0, True
    except Exception:
        return 0, 0, True


def match_akaze_descriptors(
    des1_bytes,
    shape1: Tuple[int, int],
    des2_bytes,
    shape2: Tuple[int, int],
    lowe_ratio: float = 0.60,
) -> int:
    """
    Performs KNN (k=2) feature matching on two A-KAZE descriptor sets
    using Brute-Force Matcher with Hamming norm and applies Lowe's ratio test.
    Returns the count of good matches.
    """
    good_count, _, _ = _match_akaze_and_verify(des1_bytes, shape1, des2_bytes, shape2, lowe_ratio)
    return good_count



def calculate_similarity_and_confidence(
    dist: int,
    akaze_matches: int,
    stage: str,
    text_score: float = 0.0,
) -> Tuple[float, str]:
    """
    Calculates a 0-100% visual/multimodal similarity score and confidence rating.
    """
    if stage == "pHash":
        if dist == 0:
            return 100.0, "VERY HIGH"
        elif dist <= 4:
            sim = 100.0 - (dist * 1.5)
            return round(sim, 1), "VERY HIGH"
        elif dist < 8:
            sim = 100.0 - (dist * 1.8)
            return round(sim, 1), "HIGH"
        else:  # dist 8..9
            sim = 100.0 - (dist * 2.0)
            return round(sim, 1), "HIGH"

    elif stage == "A-KAZE":
        # Combine pHash proximity with A-KAZE correspondence strength
        phash_part = max(40.0, 100.0 - (dist * 2.5))
        akaze_density = min(100.0, (akaze_matches / 100.0) * 100.0)
        sim = (0.45 * phash_part) + (0.55 * akaze_density)

        # Incorporate text similarity if available
        if text_score > 0.0:
            sim = (0.80 * sim) + (0.20 * text_score)

        sim = min(98.5, max(60.0, sim))

        if akaze_matches >= 70 and dist <= 14:
            conf = "VERY HIGH"
        elif akaze_matches >= 50 and dist <= 18:
            conf = "HIGH"
        elif akaze_matches >= 35:
            conf = "MEDIUM"
        else:
            conf = "LOW"
        return round(sim, 1), conf

    return 0.0, "LOW"


def generate_match_explanation(
    dist: int,
    akaze_matches: int,
    stage: str,
    confidence: str,
    config: DedupConfig,
    text_verdict: str = "NO_TEXT",
    ransac_inliers: int = 0,
) -> List[str]:
    """Generates an explainable breakdown for why two pages were matched."""
    points = []
    if stage == "pHash":
        points.append(f"✓ pHash Hamming distance = {dist} (below duplicate threshold of {config.phash_duplicate_threshold})")
        points.append("✓ Strong global visual structure match")
        points.append("✓ High-speed direct confirmation (A-KAZE feature check bypassed)")
    elif stage == "A-KAZE":
        points.append(f"✓ pHash distance = {dist} fell in ambiguous verification zone ({config.phash_duplicate_threshold}–{config.phash_reject_threshold})")
        points.append(f"✓ A-KAZE local feature check triggered")
        points.append(f"✓ Verified {akaze_matches} invariant keypoint correspondences (exceeds threshold of {config.min_akaze_matches})")
        points.append(f"✓ Lowe's ratio test ({config.lowe_ratio:.2f}) passed successfully")
        if ransac_inliers > 0:
            points.append(f"✓ RANSAC geometric verification confirmed {ransac_inliers} consistent inliers")

    if text_verdict == "IDENTICAL_TEXT":
        points.append("✓ OCR text content confirmed identical across pages")
    elif text_verdict == "SIMILAR_TEXT":
        points.append("✓ OCR text content confirmed high overlap (>75% similarity)")

    return points


def compare_pages(
    page_a_data: Dict[str, Any],
    page_b_data: Dict[str, Any],
    config: DedupConfig = DEFAULT_CONFIG,
) -> Dict[str, Any]:
    """
    Executes two-stage cascading match between page A and page B with optional
    OCR text similarity and RANSAC geometric verification.
    """
    hash_a = page_a_data.get("phash")
    hash_b = page_b_data.get("phash")

    dist = hamming_distance(hash_a, hash_b)

    # Optional text similarity check
    text_a = page_a_data.get("extracted_text", "")
    text_b = page_b_data.get("extracted_text", "")
    text_res = evaluate_page_text_similarity(text_a, text_b)

    result = {
        "is_duplicate": False,
        "match_stage": "None",
        "phash_distance": dist,
        "akaze_matches": 0,
        "ransac_inliers": 0,
        "similarity_score": 0.0,
        "confidence": "LOW",
        "text_similarity": text_res.get("combined_text_score", 0.0),
        "text_verdict": text_res.get("verdict", "NO_TEXT"),
        "explanation": [],
    }

    # Tier 1: Fast pHash check
    if dist < config.phash_duplicate_threshold:
        sim, conf = calculate_similarity_and_confidence(dist, 0, "pHash")
        result.update({
            "is_duplicate": True,
            "match_stage": "pHash",
            "similarity_score": sim,
            "confidence": conf,
            "explanation": generate_match_explanation(
                dist, 0, "pHash", conf, config, text_verdict=text_res.get("verdict", "NO_TEXT")
            ),
        })
        return result

    if dist > config.phash_reject_threshold:
        # Definite unique
        result["explanation"] = [f"✗ pHash distance = {dist} exceeds reject threshold of {config.phash_reject_threshold}"]
        return result

    # Tier 2: A-KAZE verification for ambiguous distance
    des_a = page_a_data.get("akaze_des")
    shape_a = page_a_data.get("akaze_shape", (0, 0))
    des_b = page_b_data.get("akaze_des")
    shape_b = page_b_data.get("akaze_shape", (0, 0))

    if _descriptor_count(des_a, shape_a) < 15 or _descriptor_count(des_b, shape_b) < 15:
        result["explanation"] = ["✗ Insufficient visual keypoints for A-KAZE verification"]
        return result

    good_matches, ransac_inliers, ransac_passed = _match_akaze_and_verify(
        des_a,
        shape_a,
        des_b,
        shape_b,
        lowe_ratio=config.lowe_ratio,
        pts1=page_a_data.get("kps_pts"),
        pts2=page_b_data.get("kps_pts"),
    )
    result["akaze_matches"] = good_matches
    result["ransac_inliers"] = ransac_inliers

    if good_matches >= config.min_akaze_matches and ransac_passed:
        sim, conf = calculate_similarity_and_confidence(
            dist, good_matches, "A-KAZE", text_score=text_res.get("combined_text_score", 0.0)
        )
        result.update({
            "is_duplicate": True,
            "match_stage": "A-KAZE",
            "similarity_score": sim,
            "confidence": conf,
            "explanation": generate_match_explanation(
                dist, good_matches, "A-KAZE", conf, config,
                text_verdict=text_res.get("verdict", "NO_TEXT"),
                ransac_inliers=ransac_inliers
            ),
        })
    elif good_matches >= config.min_akaze_matches and not ransac_passed:
        result["explanation"] = [
            f"✗ A-KAZE found {good_matches} descriptor matches, but RANSAC geometric verification rejected the pair ({ransac_inliers} inliers)."
        ]
    else:
        result["explanation"] = [
            f"✗ pHash distance was {dist}, but A-KAZE found only {good_matches} matches (required: {config.min_akaze_matches})"
        ]

    return result
