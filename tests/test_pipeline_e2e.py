"""Exercise the sample PDF through page reading, fingerprinting, matching, and clustering."""

import os
from config.settings import DEFAULT_CONFIG
from core.pdf_processor import get_page_count, render_page_bytes
from core.fingerprint import create_page_fingerprint
from core.matcher import compare_pages
from core.clustering import cluster_pages


def test_e2e_sample_pdf_pipeline():
    sample_path = os.path.join(os.path.dirname(__file__), "..", "assets", "sample.pdf")
    assert os.path.exists(sample_path)

    # 1. Page count
    page_count = get_page_count(sample_path)
    assert page_count == 20

    # 2. Render page bytes test
    jpeg_bytes = render_page_bytes(sample_path, 1, dpi=100)
    assert len(jpeg_bytes) > 0
    assert jpeg_bytes.startswith(b"\xff\xd8")  # JPEG magic bytes

    # 3. Fingerprint test on first 5 pages
    fingerprints = {}
    for p in range(1, 6):
        fp = create_page_fingerprint(sample_path, p, dpi=120, akaze_size=384, max_descriptors=400)
        assert fp["phash"] is not None
        fingerprints[p] = fp

    # 4. Pairwise comparison
    duplicate_pairs = []
    for i in range(1, 6):
        for j in range(i + 1, 6):
            res = compare_pages(fingerprints[i], fingerprints[j], config=DEFAULT_CONFIG)
            if res["is_duplicate"]:
                duplicate_pairs.append((i, j))

    # 5. Union-Find clustering
    clusters = cluster_pages(list(range(1, 6)), duplicate_pairs)
    assert isinstance(clusters, list)
