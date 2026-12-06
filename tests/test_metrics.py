"""Check overlap percentages, document verdicts, and dashboard metric calculations."""

from core.metrics import (
    calculate_overlap_matrix,
    calculate_dashboard_metrics,
)


def test_overlap_matrix_and_verdicts():
    documents = [
        {"filename": "DocA.pdf", "total_pages": 10},
        {"filename": "DocB.pdf", "total_pages": 10},
    ]

    # Cluster with 6 shared duplicate pages between DocA and DocB
    members = []
    for p in range(1, 7):
        members.append({"pdf_filename": "DocA.pdf", "page_number": p, "active": True})
        members.append({"pdf_filename": "DocB.pdf", "page_number": p, "active": True})

    clusters = [{"cluster_index": 1, "members": members}]

    res = calculate_overlap_matrix(documents, clusters)
    details = res["pair_details"]
    assert len(details) == 1
    # 6 shared pages out of min(10, 10) = 60.0%
    assert details[0]["overlap_pct"] == 60.0
    assert details[0]["verdict"] == "DUPLICATE"


def test_dashboard_metrics_calculation():
    clusters = [
        {
            "cluster_index": 1,
            "members": [
                {"pdf_filename": "A.pdf", "page_number": 1, "active": True},
                {"pdf_filename": "B.pdf", "page_number": 1, "active": True},
            ],
        }
    ]

    metrics = calculate_dashboard_metrics(
        total_docs=2,
        total_pages=10,
        clusters=clusters,
        processing_time=2.0,
        total_comparisons=45,
    )

    assert metrics["total_documents"] == 2
    assert metrics["total_pages"] == 10
    assert metrics["duplicate_pages"] == 1
    assert metrics["unique_pages"] == 9
    assert metrics["redundancy_pct"] == 10.0
    assert metrics["pages_per_sec"] == 5.0
