"""
core/visual_evidence.py
-----------------------
Explainable visual evidence generator and keypoint correspondence overlay.

Why Visual Overlays?
--------------------
When a reviewer or stakeholder is presented with a duplicate detection verdict,
a raw score (e.g. "94% similarity") can feel like a black box.

This module generates an interactive side-by-side visual image using OpenCV's `cv2.drawMatches`:
- Page A and Page B are placed side-by-side.
- Colored correspondence lines connect verified RANSAC inlier keypoints between identical paragraphs,
  headers, logos, diagrams, or stamps.
- Reviewers instantly see visual proof of WHY the two pages were matched.
"""

from typing import Tuple, Dict, Any, Optional
import cv2
from core.pdf_processor import render_page
from core.geometric_verification import match_and_verify_keypoints


def generate_match_overlay(
    pdf_path_a: str,
    page_num_a: int,
    pdf_path_b: str,
    page_num_b: int,
    dpi: int = 120,
    max_matches_to_draw: int = 40,
) -> Tuple[Optional[bytes], Dict[str, Any]]:
    """
    Renders Page A and Page B in RAM, detects A-KAZE keypoints, applies RANSAC,
    and draws side-by-side correspondence lines connecting inliers.

    Returns:
    --------
    (overlay_jpeg_bytes, match_info_dict)
    """
    try:
        # Render pages in RAM (no disk files created)
        pil_a, gray_a = render_page(pdf_path_a, page_num_a, dpi=dpi)
        pil_b, gray_b = render_page(pdf_path_b, page_num_b, dpi=dpi)

        # Detect A-KAZE keypoints on both images
        akaze = cv2.AKAZE_create()
        kps_a, des_a = akaze.detectAndCompute(gray_a, None)
        kps_b, des_b = akaze.detectAndCompute(gray_b, None)

        if des_a is None or des_b is None or len(des_a) < 10 or len(des_b) < 10:
            return None, {
                "inlier_count": 0,
                "is_match": False,
                "reason": "Insufficient visual keypoints detected.",
            }

        # Run RANSAC geometric verification
        verification = match_and_verify_keypoints(
            kps_a, des_a, kps_b, des_b, lowe_ratio=0.65, reproj_threshold=5.0
        )

        inlier_matches = verification["good_matches"]
        # Limit to top matches for a clean, readable overlay
        display_matches = inlier_matches[:max_matches_to_draw]

        # Convert grayscale arrays to BGR for color line drawing
        color_a = cv2.cvtColor(gray_a, cv2.COLOR_GRAY2BGR)
        color_b = cv2.cvtColor(gray_b, cv2.COLOR_GRAY2BGR)

        # Draw matches side-by-side with distinct colored lines
        overlay_bgr = cv2.drawMatches(
            color_a,
            kps_a,
            color_b,
            kps_b,
            display_matches,
            None,
            matchColor=(0, 220, 100),       # Vibrant Green for inlier lines
            singlePointColor=(0, 165, 255), # Orange for keypoint circles
            flags=cv2.DrawMatchesFlags_NOT_DRAW_SINGLE_POINTS,
        )

        # Encode to JPEG bytes in RAM
        _, encoded_jpeg = cv2.imencode(".jpg", overlay_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        overlay_bytes = encoded_jpeg.tobytes()

        info = {
            "total_keypoints_a": len(kps_a),
            "total_keypoints_b": len(kps_b),
            "raw_matches": verification["raw_matches"],
            "inlier_count": verification["inlier_count"],
            "inlier_ratio": verification["inlier_ratio"],
            "is_geometric_match": verification["is_geometric_duplicate"],
            "displayed_lines": len(display_matches),
        }

        return overlay_bytes, info

    except Exception as e:
        return None, {"error": str(e), "is_match": False}

