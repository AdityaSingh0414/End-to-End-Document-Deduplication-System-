"""Convenient public imports for the PDF processing and duplicate-detection engine."""

from .pdf_processor import (
    get_page_count,
    render_page,
    render_page_bytes,
    extract_page_text,
)
from .fingerprint import (
    extract_akaze_features,
    create_page_fingerprint,
    process_page_worker,
)
from .matcher import (
    match_akaze_descriptors,
    compare_pages,
    calculate_similarity_and_confidence,
    generate_match_explanation,
)
from .clustering import UnionFind, cluster_pages
from .pipeline import (
    select_comparison_pairs,
    run_pairwise_comparisons,
    deduplicate_pages,
)
from .metrics import (
    calculate_overlap_matrix,
    classify_duplicates_intra_vs_cross,
    calculate_dashboard_metrics,
)
from .reviewer import (
    get_review_queue,
    update_member_review_status,
    recalculate_clusters_for_session,
)

__all__ = [
    "get_page_count",
    "render_page",
    "render_page_bytes",
    "extract_page_text",
    "extract_akaze_features",
    "create_page_fingerprint",
    "process_page_worker",
    "match_akaze_descriptors",
    "compare_pages",
    "calculate_similarity_and_confidence",
    "generate_match_explanation",
    "UnionFind",
    "cluster_pages",
    "select_comparison_pairs",
    "run_pairwise_comparisons",
    "deduplicate_pages",
    "calculate_overlap_matrix",
    "classify_duplicates_intra_vs_cross",
    "calculate_dashboard_metrics",
    "get_review_queue",
    "update_member_review_status",
    "recalculate_clusters_for_session",
]

