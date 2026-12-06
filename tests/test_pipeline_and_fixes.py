"""
tests/test_pipeline_and_fixes.py
--------------------------------
Regression tests for the shared deduplication pipeline (`core/pipeline.py`),
preset normalisation, the human-review queue and the REST API surface.

These tests guard against previously shipped bugs:
  * `DedupConfig.from_preset("HIGH ACCURACY")` silently falling back to BALANCED.
  * The upload pipeline comparing every pair with a throw-away "dummy" value.
  * The review queue asking reviewers to validate a cluster against itself.
"""

import os

import pytest

from config.settings import DedupConfig
from core.pipeline import (
    deduplicate_pages,
    run_pairwise_comparisons,
    select_comparison_pairs,
)
from database.db import init_db, get_db
from database.models import (
    ClusterMember,
    Document,
    DuplicateCluster,
    PageRecord,
    UploadSession,
)
from core.reviewer import get_review_queue, recalculate_clusters_for_session


# --- Preset normalisation -------------------------------------------------

@pytest.mark.parametrize(
    "label, expected_mode, expected_dpi",
    [
        ("FAST", "FAST", 120),
        ("balanced", "BALANCED", 150),
        ("HIGH ACCURACY", "HIGH_ACCURACY", 180),
        ("high-accuracy", "HIGH_ACCURACY", 180),
        ("High_Accuracy", "HIGH_ACCURACY", 180),
        ("", "BALANCED", 150),
        ("not-a-real-preset", "BALANCED", 150),
    ],
)
def test_preset_normalization(label, expected_mode, expected_dpi):
    cfg = DedupConfig.from_preset(label)
    assert cfg.mode == expected_mode
    assert cfg.render_dpi == expected_dpi


def test_high_accuracy_preset_is_stricter_than_fast():
    fast = DedupConfig.from_preset("FAST")
    accurate = DedupConfig.from_preset("HIGH ACCURACY")
    assert accurate.phash_duplicate_threshold < fast.phash_duplicate_threshold
    assert accurate.min_akaze_matches > fast.min_akaze_matches
    assert accurate.lowe_ratio < fast.lowe_ratio


# --- Candidate pair selection --------------------------------------------

def test_select_pairs_prunes_distant_hashes():
    config = DedupConfig(phash_reject_threshold=22, max_exhaustive_pages=300)
    records = [
        {"id": 1, "phash": "0000000000000000"},
        {"id": 2, "phash": "0000000000000000"},  # identical -> must be kept
        {"id": 3, "phash": "ffffffffffffffff"},  # 64 bits away -> pruned
    ]

    pairs, stats = select_comparison_pairs(records, config=config)

    assert (1, 2) in pairs
    assert (1, 3) not in pairs
    assert (2, 3) not in pairs
    assert stats["method"] == "exhaustive_hamming"
    assert stats["exhaustive_pairs"] == 3
    assert stats["candidate_pairs"] == 1
    assert 0.0 <= stats["pruning_ratio_pct"] <= 100.0


def test_select_pairs_keeps_pages_without_hash():
    config = DedupConfig(phash_reject_threshold=22)
    records = [
        {"id": 1, "phash": ""},
        {"id": 2, "phash": "ffffffffffffffff"},
        {"id": 3, "phash": "0000000000000000"},
    ]
    pairs, _ = select_comparison_pairs(records, config=config)
    # Pages without a usable hash can never be pruned safely.
    assert (1, 2) in pairs
    assert (1, 3) in pairs


def test_select_pairs_empty_and_single_page():
    pairs, stats = select_comparison_pairs([], DedupConfig())
    assert pairs == []
    assert stats["method"] == "none"
    assert stats["exhaustive_pairs"] == 0

    pairs, stats = select_comparison_pairs([{"id": 1, "phash": "0" * 16}], DedupConfig())
    assert pairs == []
    assert stats["method"] == "none"


def test_select_pairs_uses_index_for_large_corpora():
    config = DedupConfig(phash_reject_threshold=22, max_exhaustive_pages=5)
    records = [{"id": i, "phash": f"{i:016x}"} for i in range(1, 9)]
    records.append({"id": 99, "phash": f"{1:016x}"})  # duplicate of page 1
    pairs, stats = select_comparison_pairs(records, config=config)
    assert stats["method"] == "phash_index"
    assert stats["exhaustive_pairs"] == (9 * 8) // 2
    assert (1, 99) in pairs


# --- Comparison + clustering ---------------------------------------------

def test_run_pairwise_comparisons_reports_telemetry():
    records = [
        {"id": 1, "phash": "0000000000000000"},
        {"id": 2, "phash": "0000000000000001"},
    ]
    result = run_pairwise_comparisons(records, [(1, 2)], config=DedupConfig())
    assert result["pairs_evaluated"] == 1
    assert result["akaze_pairs"] == 0
    assert len(result["matches"]) == 1
    assert result["matches"][0]["similarity_score"] > 90.0


def test_deduplicate_pages_clusters_synthetic_duplicates():
    records = [
        {"id": 1, "phash": "aaaa0000bbbb1111"},
        {"id": 2, "phash": "aaaa0000bbbb1111"},  # duplicate of 1
        {"id": 3, "phash": "ffff9999cccc2222"},  # unique
    ]
    result = deduplicate_pages(records, config=DedupConfig())

    assert result["clusters"] == [[1, 2]]
    assert result["stats"]["clusters_found"] == 1
    assert result["stats"]["duplicate_pairs"] == 1


def test_deduplicate_pages_progress_callback():
    seen = []
    records = [
        {"id": 1, "phash": "0000000000000000"},
        {"id": 2, "phash": "0000000000000000"},
    ]
    deduplicate_pages(
        records, config=DedupConfig(), progress_callback=lambda done, total: seen.append((done, total))
    )
    assert seen == [(1, 1)]


# --- Review queue ---------------------------------------------------------

def _build_session_with_cluster():
    init_db()
    with get_db() as db:
        session = UploadSession(status="COMPLETED", total_documents=1, total_pages=2)
        db.add(session)
        db.flush()

        doc = Document(session_id=session.id, filename="review.pdf", file_path="/tmp/review.pdf", total_pages=2)
        db.add(doc)
        db.flush()

        pages = []
        for n in (1, 2):
            page = PageRecord(document_id=doc.id, page_number=n, phash="0" * 16)
            db.add(page)
            db.flush()
            pages.append(page)

        cluster = DuplicateCluster(session_id=session.id, cluster_index=1)
        db.add(cluster)
        db.flush()

        for page in pages:
            db.add(ClusterMember(
                cluster_id=cluster.id,
                page_id=page.id,
                match_stage="pHash",
                phash_distance=0,
                similarity_score=100.0,
                confidence="VERY HIGH",
                active=True,
                review_status="PENDING",
            ))

        return session.id, cluster.id


def test_review_queue_skips_representative_member():
    session_id, _ = _build_session_with_cluster()
    queue = get_review_queue(session_id)
    assert len(queue) == 1  # One representative + one candidate -> exactly one review item.


def test_recalculate_clusters_disbands_and_renumbers():
    from core.reviewer import update_member_review_status

    session_id, cluster_id = _build_session_with_cluster()
    queue = get_review_queue(session_id)
    assert queue, "Expected a pending review item"

    update_member_review_status(queue[0]["member_id"], "NOT_DUPLICATE")
    recalculate_clusters_for_session(session_id)

    with get_db() as db:
        # Only one active member remains, so the cluster must be disbanded.
        assert db.query(DuplicateCluster).filter(DuplicateCluster.id == cluster_id).first() is None
    assert get_review_queue(session_id) == []


# --- REST API surface -----------------------------------------------------

def test_api_routes_and_health_payload():
    from api.main import app, health_check

    paths = {route.path for route in app.routes}
    assert "/api/v1/health" in paths
    assert "/api/v1/compare-pages" in paths
    assert "/api/v1/deduplicate" in paths
    assert "/" in paths

    payload = health_check()
    assert payload["status"] == "healthy"
    assert payload["version"]
    assert "T" in payload["timestamp"]


def test_api_rejects_non_pdf_upload():
    from fastapi import HTTPException
    from api.main import _write_temp_pdf

    with pytest.raises(HTTPException) as excinfo:
        _write_temp_pdf(b"this is definitely not a pdf")
    assert excinfo.value.status_code == 400


def test_api_accepts_temp_pdf_and_cleans_up():
    from api.main import _write_temp_pdf

    sample = os.path.join(os.path.dirname(__file__), "..", "assets", "sample.pdf")
    if not os.path.exists(sample):
        pytest.skip("sample.pdf not available")

    with open(sample, "rb") as fh:
        content = fh.read()

    path = _write_temp_pdf(content)
    try:
        assert os.path.exists(path)
        assert path.endswith(".pdf")
    finally:
        os.remove(path)
