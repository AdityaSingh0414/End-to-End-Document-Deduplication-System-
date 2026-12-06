"""Turn a PDF page into compact pHash, A-KAZE, keypoint, and optional text features."""

import cv2
import numpy as np
from typing import Dict, Any, Tuple
from core.pdf_processor import render_page, extract_page_text
from utils.hashing import compute_phash


def _extract_akaze_with_points(
    gray_arr: np.ndarray,
    target_size: int = 512,
    max_descriptors: int = 800,
) -> Tuple[bytes, Tuple[int, int], np.ndarray]:
    """Detects A-KAZE keypoints and returns (des_bytes, des_shape, pts_Nx2)."""
    resized = cv2.resize(gray_arr, (target_size, target_size), interpolation=cv2.INTER_AREA)
    akaze = cv2.AKAZE_create()
    kps, des = akaze.detectAndCompute(resized, None)
    if des is not None and len(des) > 0:
        des = des[:max_descriptors]
        kps = kps[:max_descriptors]
        pts = np.array([kp.pt for kp in kps], dtype=np.float32)
        return des.tobytes(), des.shape, pts
    return b"", (0, 0), np.empty((0, 2), dtype=np.float32)


def extract_akaze_features(
    gray_arr: np.ndarray,
    target_size: int = 512,
    max_descriptors: int = 800,
) -> Tuple[bytes, Tuple[int, int]]:
    """
    Downsamples the grayscale image to (target_size, target_size),
    detects A-KAZE keypoints, and extracts binary descriptors.
    Returns (bytes, (rows, cols)).
    """
    des_bytes, des_shape, _ = _extract_akaze_with_points(
        gray_arr, target_size=target_size, max_descriptors=max_descriptors
    )
    return des_bytes, des_shape


def create_page_fingerprint(
    pdf_path: str,
    page_number: int,
    dpi: int = 150,
    akaze_size: int = 512,
    max_descriptors: int = 800,
    extract_text: bool = False,
) -> Dict[str, Any]:
    """
    Renders the page in RAM, computes pHash, A-KAZE descriptors, and keypoint coordinates,
    optionally extracts text, and immediately discards the rendered image.
    """
    pil_img, gray_arr = render_page(pdf_path, page_number, dpi=dpi)
    phash_str = compute_phash(pil_img)
    des_bytes, des_shape, pts = _extract_akaze_with_points(
        gray_arr, target_size=akaze_size, max_descriptors=max_descriptors
    )

    text_content = ""
    if extract_text:
        text_content = extract_page_text(pdf_path, page_number)

    # Immediately release in-memory images
    del pil_img
    del gray_arr

    return {
        "phash": phash_str,
        "akaze_des": des_bytes,
        "akaze_shape": des_shape,
        "kps_pts": pts,
        "extracted_text": text_content,
    }


def process_page_worker(args: Tuple) -> Dict[str, Any]:
    """
    Standalone top-level worker function for ProcessPoolExecutor.
    Receives: (page_id, pdf_path, page_number, dpi, akaze_size, max_descriptors, extract_text)
    Returns: dictionary with page_id, fingerprints, and error handling.
    """
    page_id, pdf_path, page_number, dpi, akaze_size, max_descriptors, extract_text = args
    result = {
        "page_id": page_id,
        "phash": None,
        "akaze_des": None,
        "akaze_shape": (0, 0),
        "extracted_text": "",
        "error": None,
    }
    try:
        fp = create_page_fingerprint(
            pdf_path=pdf_path,
            page_number=page_number,
            dpi=dpi,
            akaze_size=akaze_size,
            max_descriptors=max_descriptors,
            extract_text=extract_text,
        )
        result.update(fp)
    except Exception as exc:
        result["error"] = str(exc)

    return result
