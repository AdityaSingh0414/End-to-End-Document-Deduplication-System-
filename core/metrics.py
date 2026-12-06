"""Calculate duplicate/overlap summaries and assemble database data for the UI."""

from collections import defaultdict
from typing import Dict, List, Any, Tuple


def calculate_overlap_matrix(
    documents: List[Dict[str, Any]],
    clusters: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Computes pairwise document overlap percentages and classification verdicts.
    Formula:
      Overlap % = Shared Duplicate Pages / min(Pages A, Pages B) * 100
    Verdicts:
      >= 60%: DUPLICATE
      >= 20% and < 60%: PARTIAL DUPLICATE
      < 20%: MOSTLY UNIQUE
    """
    doc_page_counts = {d["filename"]: d["total_pages"] for d in documents}
    doc_names = sorted(list(doc_page_counts.keys()))

    # Track shared pages between document pairs
    pair_shared_counts = defaultdict(int)

    for cluster in clusters:
        members = [m for m in cluster.get("members", []) if m.get("active", True)]
        if len(members) < 2:
            continue

        # Group page numbers by document filename
        doc_pages_in_cluster = defaultdict(set)
        for m in members:
            doc_pages_in_cluster[m["pdf_filename"]].add(m["page_number"])

        cluster_docs = [d for d in doc_pages_in_cluster.keys() if d in doc_page_counts]
        for i in range(len(cluster_docs)):
            for j in range(i + 1, len(cluster_docs)):
                doc_a, doc_b = cluster_docs[i], cluster_docs[j]
                pair_key = tuple(sorted([doc_a, doc_b]))
                # Count of shared pages between them in this cluster
                shared = min(len(doc_pages_in_cluster[doc_a]), len(doc_pages_in_cluster[doc_b]))
                pair_shared_counts[pair_key] += shared

    matrix_rows = []
    pair_details = []

    for i, doc_a in enumerate(doc_names):
        row = {"Document": doc_a}
        for j, doc_b in enumerate(doc_names):
            if doc_a == doc_b:
                row[doc_b] = 100.0
            else:
                pair_key = tuple(sorted([doc_a, doc_b]))
                shared = pair_shared_counts.get(pair_key, 0)
                min_pages = min(doc_page_counts[doc_a], doc_page_counts[doc_b])
                pct = round((shared / min_pages * 100.0), 1) if min_pages > 0 else 0.0
                row[doc_b] = pct

                if i < j:
                    verdict = (
                        "DUPLICATE" if pct >= 60.0 else
                        "PARTIAL DUPLICATE" if pct >= 20.0 else
                        "MOSTLY UNIQUE"
                    )
                    pair_details.append({
                        "doc_a": doc_a,
                        "doc_b": doc_b,
                        "shared_pages": shared,
                        "pages_a": doc_page_counts[doc_a],
                        "pages_b": doc_page_counts[doc_b],
                        "overlap_pct": pct,
                        "verdict": verdict,
                    })
        matrix_rows.append(row)

    return {
        "doc_names": doc_names,
        "matrix_rows": matrix_rows,
        "pair_details": pair_details,
    }


def classify_duplicates_intra_vs_cross(
    clusters: List[Dict[str, Any]]
) -> Tuple[int, int, List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Categorizes duplicates into Intra-PDF (duplicates within the same PDF)
    and Cross-PDF (duplicates across different PDFs).
    Returns (intra_count, cross_count, intra_clusters, cross_clusters).
    """
    intra_count = 0
    cross_count = 0
    intra_clusters = []
    cross_clusters = []

    for cluster in clusters:
        active_members = [m for m in cluster.get("members", []) if m.get("active", True)]
        if len(active_members) < 2:
            continue

        doc_names = {m["pdf_filename"] for m in active_members}
        redundant_pages_in_cluster = len(active_members) - 1

        if len(doc_names) == 1:
            intra_count += redundant_pages_in_cluster
            intra_clusters.append(cluster)
        else:
            cross_count += redundant_pages_in_cluster
            cross_clusters.append(cluster)

    return intra_count, cross_count, intra_clusters, cross_clusters


def calculate_dashboard_metrics(
    total_docs: int,
    total_pages: int,
    clusters: List[Dict[str, Any]],
    processing_time: float = 0.0,
    total_comparisons: int = 0,
    akaze_comparisons: int = 0,
) -> Dict[str, Any]:
    """Computes all summary metrics for the dashboard."""
    active_pages_in_clusters = 0
    total_duplicate_pages = 0
    active_cluster_count = 0

    for c in clusters:
        active_m = [m for m in c.get("members", []) if m.get("active", True)]
        if len(active_m) >= 2:
            active_cluster_count += 1
            active_pages_in_clusters += len(active_m)
            total_duplicate_pages += (len(active_m) - 1)

    unique_pages = max(0, total_pages - total_duplicate_pages)
    redundancy_pct = round((total_duplicate_pages / total_pages * 100.0), 1) if total_pages > 0 else 0.0

    intra_cnt, cross_cnt, _, _ = classify_duplicates_intra_vs_cross(clusters)

    pages_per_sec = round(total_pages / processing_time, 1) if processing_time > 0 else 0.0
    phash_filtered = max(0, total_comparisons - akaze_comparisons)
    phash_filter_pct = (
        round(phash_filtered / total_comparisons * 100.0, 1) if total_comparisons > 0 else 100.0
    )

    return {
        "total_documents": total_docs,
        "total_pages": total_pages,
        "unique_pages": unique_pages,
        "duplicate_pages": total_duplicate_pages,
        "duplicate_clusters": active_cluster_count,
        "redundancy_pct": redundancy_pct,
        "intra_pdf_duplicates": intra_cnt,
        "cross_pdf_duplicates": cross_cnt,
        "processing_time": round(processing_time, 2),
        "pages_per_sec": pages_per_sec,
        "total_comparisons": total_comparisons,
        "akaze_comparisons": akaze_comparisons,
        "phash_filter_pct": phash_filter_pct,
    }


def load_session_snapshot(session_id: int, include_matches: bool = False) -> Dict[str, Any]:
    """
    Loads a session's documents, clusters, metrics, and overlap matrix from SQLite
    in one unified call so Dashboard, Results, and Reports share identical data.
    """
    from database.db import get_db
    from database.models import UploadSession, Document, DuplicateCluster, MatchRecord
    from utils.file_utils import resolve_pdf_path

    with get_db() as db:
        session = db.query(UploadSession).filter(UploadSession.id == session_id).first()
        if not session:
            return {}

        session_info = {
            "id": session.id,
            "status": session.status,
            "created_at": session.created_at.strftime("%b %d, %Y • %H:%M:%S") if session.created_at else "N/A",
            "total_pages": session.total_pages or 0,
            "processing_time": session.processing_time or 0.0,
            "total_comparisons": session.total_comparisons or 0,
            "akaze_comparisons": session.akaze_comparisons or 0,
        }

        docs = db.query(Document).filter(Document.session_id == session_id).all()
        docs_data = [
            {
                "id": d.id,
                "filename": d.filename,
                "file_path": resolve_pdf_path(d.file_path, session_id, d.filename) or d.file_path,
                "total_pages": d.total_pages,
                "file_size": d.file_size,
            }
            for d in docs
        ]

        clusters = (
            db.query(DuplicateCluster)
            .filter(DuplicateCluster.session_id == session_id)
            .order_by(DuplicateCluster.cluster_index)
            .all()
        )

        clusters_data = []
        for c in clusters:
            members = []
            for m in c.members:
                if m.page is None or m.page.document is None:
                    continue
                doc = m.page.document
                members.append(
                    {
                        "id": m.id,
                        "member_id": m.id,
                        "page_id": m.page_id,
                        "pdf_filename": doc.filename,
                        "pdf_path": resolve_pdf_path(doc.file_path, session_id, doc.filename) or doc.file_path,
                        "page_number": m.page.page_number,
                        "match_stage": m.match_stage,
                        "phash_distance": m.phash_distance,
                        "akaze_matches": m.akaze_matches,
                        "similarity_score": m.similarity_score,
                        "confidence": m.confidence,
                        "active": m.active,
                        "review_status": m.review_status,
                    }
                )
            clusters_data.append(
                {
                    "id": c.id,
                    "cluster_id": c.id,
                    "cluster_index": c.cluster_index,
                    "members": members,
                }
            )

        matches_data = []
        if include_matches:
            matches = db.query(MatchRecord).filter(MatchRecord.session_id == session_id).all()
            for mr in matches:
                if mr.page_a is None or mr.page_b is None:
                    continue
                matches_data.append(
                    {
                        "document_a": mr.page_a.document.filename if mr.page_a.document else "",
                        "page_a": mr.page_a.page_number,
                        "document_b": mr.page_b.document.filename if mr.page_b.document else "",
                        "page_b": mr.page_b.page_number,
                        "phash_distance": mr.phash_distance,
                        "akaze_matches": mr.akaze_matches,
                        "similarity_score": mr.similarity_score,
                        "confidence": mr.confidence,
                        "match_stage": mr.match_stage,
                        "review_status": "CONFIRMED" if mr.is_duplicate else "REJECTED",
                    }
                )

    total_docs = len(docs_data)
    total_pages = session_info["total_pages"] or sum(d["total_pages"] for d in docs_data)
    fallback_comps = (total_pages * (total_pages - 1)) // 2 if total_pages > 1 else 0
    total_comps = session_info["total_comparisons"] if session_info["total_comparisons"] > 0 else fallback_comps
    akaze_comps = max(0, session_info["akaze_comparisons"])

    metrics = calculate_dashboard_metrics(
        total_docs=total_docs,
        total_pages=total_pages,
        clusters=clusters_data,
        processing_time=session_info["processing_time"],
        total_comparisons=total_comps,
        akaze_comparisons=akaze_comps,
    )
    overlap = calculate_overlap_matrix(docs_data, clusters_data)

    return {
        "session": session_info,
        "documents": docs_data,
        "clusters": clusters_data,
        "matches": matches_data,
        "metrics": metrics,
        "overlap": overlap,
    }
