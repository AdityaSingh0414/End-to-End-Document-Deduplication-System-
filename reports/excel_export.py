"""Build a multi-sheet Excel workbook from session metrics and duplicate records."""

import io
import pandas as pd
from typing import Dict, List, Any


def generate_excel_bytes(
    metrics: Dict[str, Any],
    matches_data: List[Dict[str, Any]],
    clusters_data: List[Dict[str, Any]],
    overlap_matrix_rows: List[Dict[str, Any]],
) -> bytes:
    """
    Generates a multi-tab Excel workbook containing:
    - Executive Summary
    - Duplicate Pairs
    - Clusters Summary
    - Document Overlap Matrix
    """
    output = io.BytesIO()

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        # Sheet 1: Executive Summary
        metrics_flat = [
            {"Metric": "Total Documents", "Value": metrics.get("total_documents", 0)},
            {"Metric": "Total Pages", "Value": metrics.get("total_pages", 0)},
            {"Metric": "Unique Pages", "Value": metrics.get("unique_pages", 0)},
            {"Metric": "Duplicate Pages", "Value": metrics.get("duplicate_pages", 0)},
            {"Metric": "Duplicate Clusters", "Value": metrics.get("duplicate_clusters", 0)},
            {"Metric": "Redundancy %", "Value": f"{metrics.get('redundancy_pct', 0.0)}%"},
            {"Metric": "Cross-PDF Duplicates", "Value": metrics.get("cross_pdf_duplicates", 0)},
            {"Metric": "Intra-PDF Duplicates", "Value": metrics.get("intra_pdf_duplicates", 0)},
            {"Metric": "Processing Time (s)", "Value": metrics.get("processing_time", 0.0)},
            {"Metric": "Speed (pages/sec)", "Value": metrics.get("pages_per_sec", 0.0)},
            {"Metric": "pHash Filtering %", "Value": f"{metrics.get('phash_filter_pct', 100.0)}%"},
        ]
        df_summary = pd.DataFrame(metrics_flat)
        df_summary.to_excel(writer, sheet_name="Summary", index=False)

        # Sheet 2: Duplicate Pairs
        if matches_data:
            df_matches = pd.DataFrame(matches_data)
        else:
            df_matches = pd.DataFrame(columns=[
                "document_a", "page_a", "document_b", "page_b",
                "similarity_score", "confidence", "match_stage", "review_status"
            ])
        df_matches.to_excel(writer, sheet_name="Duplicate Pairs", index=False)

        # Sheet 3: Clusters
        cluster_rows = []
        for c in clusters_data:
            c_idx = c.get("cluster_index", 0)
            for m in c.get("members", []):
                cluster_rows.append({
                    "Cluster Index": c_idx,
                    "Document": m.get("pdf_filename", ""),
                    "Page Number": m.get("page_number", 0),
                    "Match Stage": m.get("match_stage", ""),
                    "Similarity Score": m.get("similarity_score", 0.0),
                    "Confidence": m.get("confidence", ""),
                    "Review Status": m.get("review_status", "PENDING"),
                    "Active": m.get("active", True),
                })
        df_clusters = pd.DataFrame(cluster_rows) if cluster_rows else pd.DataFrame(columns=["Cluster Index", "Document", "Page Number"])
        df_clusters.to_excel(writer, sheet_name="Clusters", index=False)

        # Sheet 4: Overlap Matrix
        if overlap_matrix_rows:
            df_overlap = pd.DataFrame(overlap_matrix_rows)
            df_overlap.to_excel(writer, sheet_name="Overlap Matrix", index=False)

    return output.getvalue()
