"""Show session summaries and download CSV, Excel, JSON, or PDF audit reports."""

import json
import streamlit as st
import pandas as pd
from core.metrics import load_session_snapshot
from reports.csv_export import generate_csv_bytes
from reports.excel_export import generate_excel_bytes
from reports.pdf_report import generate_pdf_report_bytes


def render_report_page(session_id: int):
    """Load one session's results and render report downloads and overlap recommendations."""
    st.title("Reports & Export")
    st.caption("Download audit reports and pairwise duplicate records in CSV, Excel, JSON, or PDF format.")

    if not session_id:
        st.info("No active session selected. Upload documents under Upload PDFs or choose a session in the sidebar.")
        return

    snapshot = load_session_snapshot(session_id, include_matches=True)
    if not snapshot:
        st.error("Session not found.")
        return

    session_info = snapshot["session"]
    docs_data = snapshot["documents"]
    clusters_data = snapshot["clusters"]
    matches_data = snapshot["matches"]
    metrics = snapshot["metrics"]
    matrix_rows = snapshot["overlap"]["matrix_rows"]
    pair_details = snapshot["overlap"]["pair_details"]

    st.subheader("Export Data")
    col_csv, col_excel, col_json, col_pdf = st.columns(4)

    with col_csv:
        st.download_button(
            label="Download CSV",
            data=generate_csv_bytes(matches_data),
            file_name=f"dedup_session_{session_id}.csv",
            mime="text/csv",
            use_container_width=True,
        )

    with col_excel:
        st.download_button(
            label="Download Excel (.xlsx)",
            data=generate_excel_bytes(metrics, matches_data, clusters_data, matrix_rows),
            file_name=f"dedup_session_{session_id}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

    with col_json:
        full_json = {
            "session_id": session_id,
            "status": session_info["status"],
            "metrics": metrics,
            "documents": docs_data,
            "overlap_matrix": matrix_rows,
            "pair_verdicts": pair_details,
            "clusters": clusters_data,
            "matches": matches_data,
        }
        st.download_button(
            label="Download JSON",
            data=json.dumps(full_json, indent=2).encode("utf-8"),
            file_name=f"dedup_session_{session_id}.json",
            mime="application/json",
            use_container_width=True,
        )

    with col_pdf:
        st.download_button(
            label="Download PDF Report",
            data=generate_pdf_report_bytes(session_id, metrics, pair_details, clusters_data),
            file_name=f"dedup_report_session_{session_id}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

    st.divider()
    st.subheader("Session Summary")
    summary_df = pd.DataFrame([
        {"Metric": "Total Documents", "Value": str(metrics["total_documents"])},
        {"Metric": "Total Pages", "Value": str(metrics["total_pages"])},
        {"Metric": "Unique Pages", "Value": str(metrics["unique_pages"])},
        {"Metric": "Duplicate Pages", "Value": str(metrics["duplicate_pages"])},
        {"Metric": "Duplicate Clusters", "Value": str(metrics["duplicate_clusters"])},
        {"Metric": "Redundancy %", "Value": f"{metrics['redundancy_pct']}%"},
        {"Metric": "Cross-PDF Duplicates", "Value": str(metrics["cross_pdf_duplicates"])},
        {"Metric": "Intra-PDF Duplicates", "Value": str(metrics["intra_pdf_duplicates"])},
    ])
    st.dataframe(summary_df, use_container_width=True, hide_index=True)

    if pair_details:
        st.subheader("Document Retention Recommendations")
        for p in pair_details:
            if p["verdict"] == "DUPLICATE":
                st.error(
                    f"**{p['doc_a']}** and **{p['doc_b']}** share **{p['overlap_pct']}%** duplicate pages "
                    f"({p['shared_pages']} pages). Verdict: **{p['verdict']}**."
                )
            elif p["verdict"] == "PARTIAL DUPLICATE":
                st.warning(
                    f"**{p['doc_a']}** and **{p['doc_b']}** share **{p['overlap_pct']}%** duplicate content. "
                    f"Verdict: **{p['verdict']}**."
                )
            else:
                st.success(
                    f"**{p['doc_a']}** and **{p['doc_b']}** share **{p['overlap_pct']}%** overlap. "
                    f"Verdict: **{p['verdict']}**."
                )
