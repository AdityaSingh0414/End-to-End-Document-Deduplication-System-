"""
core/geometric_verification.py
------------------------------
RANSAC-based geometric verification for two-tier visual document deduplication.

What is RANSAC?
---------------
When matching local invariant keypoints (A-KAZE) between two document pages, some correspondences
are correct, but others are false positives caused by visual noise or repetitive textures.

RANSAC (RANdom SAmple Consensus) estimates a 3x3 projective transformation (Homography matrix H)
mapping coordinates from Page A to Page B:
    [x_b, y_b, 1]^T ~ H * [x_a, y_a, 1]^T

Keypoint pairs that satisfy this geometric relationship within a pixel error tolerance are 'inliers'.
If a pair has sufficient inliers and a high inlier ratio, the match is mathematically certified as a
true geometric duplicate (even if rotated, cropped, or slightly scaled), drastically reducing false positives.
"""

from typing import Dict, Any
import cv2
import numpy as np


def verify_ransac_homography(
    src_pts: np.ndarray,
    dst_pts: np.ndarray,
    reproj_threshold: float = 5.0,
    min_inliers: int = 15,
    min_inlier_ratio: float = 0.25,
) -> Dict[str, Any]:
    """
    Applies RANSAC homography estimation to verify geometric consistency between two sets of matched points.

    Parameters:
    -----------
    src_pts : np.ndarray
        Array of shape (N, 2) representing (x, y) coordinates on Page A.
    dst_pts : np.ndarray
        Array of shape (N, 2) representing (x, y) coordinates on Page B.
    reproj_threshold : float
        Maximum allowed reprojection error in pixels to consider a point an inlier (default: 5.0px).
    min_inliers : int
        Minimum number of inliers required to declare the match geometrically valid (default: 15).
    min_inlier_ratio : float
        Minimum ratio of inliers / total matches required (default: 0.25).

    Returns:
    --------
    dict with:
        is_valid (bool): True if match satisfies geometric consistency.
        inlier_count (int): Number of RANSAC inliers.
        inlier_ratio (float): inlier_count / total matches.
        homography (np.ndarray or None): 3x3 transformation matrix.
        inlier_mask (list): 1 for inlier, 0 for outlier for each point pair.
    """
    total_pts = len(src_pts)
    if total_pts < 4:
        # Homography requires at least 4 point correspondences
        return {
            "is_valid": False,
            "inlier_count": 0,
            "inlier_ratio": 0.0,
            "homography": None,
            "inlier_mask": [],
            "reason": "Fewer than 4 keypoint correspondences.",
        }

    try:
        src = np.float32(src_pts).reshape(-1, 1, 2)
        dst = np.float32(dst_pts).reshape(-1, 1, 2)

        # Estimate projective homography using RANSAC
        H, mask = cv2.findHomography(src, dst, cv2.RANSAC, reproj_threshold)

        if H is None or mask is None:
            return {
                "is_valid": False,
                "inlier_count": 0,
                "inlier_ratio": 0.0,
                "homography": None,
                "inlier_mask": [],
                "reason": "Homography matrix could not be computed.",
            }

        inliers = int(np.sum(mask))
        ratio = round(inliers / total_pts, 3) if total_pts > 0 else 0.0
        mask_list = mask.flatten().tolist()

        is_valid = (inliers >= min_inliers) and (ratio >= min_inlier_ratio)

        return {
            "is_valid": is_valid,
            "inlier_count": inliers,
            "inlier_ratio": ratio,
            "homography": H,
            "inlier_mask": mask_list,
            "reason": "RANSAC verified" if is_valid else f"Inliers ({inliers}) or ratio ({ratio}) below thresholds.",
        }
    except Exception as e:
        return {
            "is_valid": False,
            "inlier_count": 0,
            "inlier_ratio": 0.0,
            "homography": None,
            "inlier_mask": [],
            "reason": f"RANSAC exception: {str(e)}",
        }


def match_and_verify_keypoints(
    kps1: list,
    des1: np.ndarray,
    kps2: list,
    des2: np.ndarray,
    lowe_ratio: float = 0.60,
    reproj_threshold: float = 5.0,
    min_inliers: int = 15,
) -> Dict[str, Any]:
    """
    Full pipeline: Takes raw OpenCV KeyPoints & Descriptors, performs BFMatcher KNN,
    filters by Lowe's ratio test, and executes RANSAC geometric verification.

    Returns:
    --------
    dict with:
        raw_matches (int): Total initial matches.
        lowe_matches (int): Matches passing Lowe's ratio test.
        inlier_count (int): RANSAC verified inliers.
        inlier_ratio (float): inlier_count / lowe_matches.
        is_geometric_duplicate (bool): Geometric decision.
        good_matches (list of cv2.DMatch): Inlier DMatch objects for visualization.
    """
    if des1 is None or des2 is None or len(des1) < 10 or len(des2) < 10:
        return {
            "raw_matches": 0,
            "lowe_matches": 0,
            "inlier_count": 0,
            "inlier_ratio": 0.0,
            "is_geometric_duplicate": False,
            "good_matches": [],
            "homography": None,
        }

    # 1. Brute-Force KNN matcher with Hamming distance
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
    knn_matches = bf.knnMatch(des1, des2, k=2)

    # 2. Lowe's ratio test
    lowe_matches = []
    src_pts = []
    dst_pts = []

    for m_tuple in knn_matches:
        if len(m_tuple) == 2:
            m, n = m_tuple
            if m.distance < lowe_ratio * n.distance:
                lowe_matches.append(m)
                src_pts.append(kps1[m.queryIdx].pt)
                dst_pts.append(kps2[m.trainIdx].pt)

    if len(lowe_matches) < 4:
        return {
            "raw_matches": len(knn_matches),
            "lowe_matches": len(lowe_matches),
            "inlier_count": len(lowe_matches),
            "inlier_ratio": 1.0 if lowe_matches else 0.0,
            "is_geometric_duplicate": False,
            "good_matches": lowe_matches,
            "homography": None,
        }

    # 3. RANSAC verification
    ransac_res = verify_ransac_homography(
        np.array(src_pts),
        np.array(dst_pts),
        reproj_threshold=reproj_threshold,
        min_inliers=min_inliers,
    )

    # Extract inlier DMatch objects for overlay visualization
    mask = ransac_res.get("inlier_mask", [])
    inlier_matches = [lowe_matches[i] for i, val in enumerate(mask) if val == 1]

    return {
        "raw_matches": len(knn_matches),
        "lowe_matches": len(lowe_matches),
        "inlier_count": ransac_res["inlier_count"],
        "inlier_ratio": ransac_res["inlier_ratio"],
        "is_geometric_duplicate": ransac_res["is_valid"],
        "good_matches": inlier_matches,
        "homography": ransac_res.get("homography"),
    }

