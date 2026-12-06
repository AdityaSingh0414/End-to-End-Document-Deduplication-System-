"""Compute perceptual hashes and compare them using Hamming distance."""

import imagehash
from PIL import Image


def compute_phash(pil_img: Image.Image) -> str:
    """Computes a 64-bit DCT perceptual hash (pHash) string for a PIL Image."""
    return str(imagehash.phash(pil_img))


def hamming_distance(hash_a: str, hash_b: str) -> int:
    """Computes the Hamming distance (bit difference) between two hex hash strings."""
    if not hash_a or not hash_b:
        return 999
    try:
        h1 = imagehash.hex_to_hash(hash_a)
        h2 = imagehash.hex_to_hash(hash_b)
        return int(h1 - h2)
    except Exception:
        return 999


def phash_similarity_percentage(dist: int) -> float:
    """
    Translates pHash Hamming distance (0 to 64) into a visual similarity percentage (0-100%).
    Hamming distance 0 = 100%
    Hamming distance 10 ≈ 84.4%
    Hamming distance 22 ≈ 65.6%
    Hamming distance >= 32 ≈ 0%
    """
    if dist <= 0:
        return 100.0
    if dist >= 40:
        return 0.0
    # Linear/logistic scale over the meaningful 0-32 range
    sim = max(0.0, (1.0 - (dist / 32.0)) * 100.0)
    return round(sim, 1)
