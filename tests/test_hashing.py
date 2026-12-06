"""Check pHash creation, Hamming-distance comparison, and similarity conversion."""

from PIL import Image
from utils.hashing import compute_phash, hamming_distance, phash_similarity_percentage


def test_phash_computation():
    # Create solid color image
    img = Image.new("RGB", (100, 100), color="white")
    h = compute_phash(img)
    assert isinstance(h, str)
    assert len(h) > 0


def test_hamming_distance_identical():
    img1 = Image.new("RGB", (100, 100), color="red")
    img2 = Image.new("RGB", (100, 100), color="red")
    h1 = compute_phash(img1)
    h2 = compute_phash(img2)
    dist = hamming_distance(h1, h2)
    assert dist == 0


def test_hamming_distance_different():
    # Random noise vs solid white
    import numpy as np
    white = Image.new("RGB", (100, 100), color="white")
    noise = Image.fromarray(np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8))
    h_white = compute_phash(white)
    h_noise = compute_phash(noise)
    dist = hamming_distance(h_white, h_noise)
    assert dist > 0


def test_phash_similarity_percentage():
    assert phash_similarity_percentage(0) == 100.0
    assert phash_similarity_percentage(40) == 0.0
    sim_10 = phash_similarity_percentage(10)
    assert 65.0 < sim_10 < 85.0
