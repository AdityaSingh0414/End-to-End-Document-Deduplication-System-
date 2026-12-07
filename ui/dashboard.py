"""Render session KPIs, charts, overlap summaries, previews, and benchmark results."""

from html import escape
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from config.settings import DedupConfig
from database.db import get_db
from database.models import UploadSession
from core.metrics import load_session_snapshot
from core.pdf_processor import render_page_bytes
from utils.file_utils import resolve_pdf_path
from ui.styles import get_plotly_theme
from ui.evaluation import render_accuracy_benchmark_section


def navigate_to(page_name: str):
    """Requests a sidebar page switch on the next rerun (before nav_radio renders)."""
    st.session_state["pending_nav"] = page_name
    st.rerun()


def render_empty_showcase_state():
    """Displays an introduction and quick-start options when no session is selected."""
    st.title("DocuLens AI - Document Deduplication System")
    st.caption(
        "In-memory visual document deduplication using 64-bit perceptual hashing (Tier 1), "
        "A-KAZE local features with RANSAC verification (Tier 2), and optional text similarity."
    )

    st.info(
        "No active analysis session is loaded yet. Run the included 20-page sample PDF or upload your own PDF files to begin."
    )

    col_demo, col_upload = st.columns([1.5, 1])
    with col_demo:
        if st.button("Load Sample Session (20 pages)", type="primary", use_container_width=True):
            with get_db() as db:
                demo_sess = (
                    db.query(UploadSession)
                    .filter(UploadSession.total_pages >= 10, UploadSession.status == "COMPLETED")
                    .order_by(UploadSession.id.desc())
                    .first()
                )
                if demo_sess:
                    st.session_state["active_session_id"] = demo_sess.id
                    st.toast(f"Loaded Session #{demo_sess.id} ({demo_sess.total_pages} pages)")
                    st.rerun()
                else:
                    navigate_to("Upload PDFs")

    with col_upload:
        if st.button("Upload PDFs", use_container_width=True):
            navigate_to("Upload PDFs")

    st.divider()
    st.subheader("How It Works")
    c1, c2, c3 = st.columns(3)
    steps = [
        ("Tier 1: Perceptual Hashing", "Computes a 64-bit DCT pHash per page to filter clearly distinct pairs quickly via Hamming distance."),
        ("Tier 2: A-KAZE + RANSAC", "Matches invariant local keypoints with Lowe's ratio test and validates planar geometry with RANSAC homography."),
        ("In-Memory Processing", "Pages are rendered into RAM with PyMuPDF without saving temporary PNG/JPEG files to disk."),
    ]
    for col, (heading, body) in zip([c1, c2, c3], steps):
        with col:
            with st.container(border=True):
                st.markdown(f"**{heading}**")
                st.caption(body)

    _render_evaluation_section()


def _render_verdict_banner(metrics: dict):
    """Displays a concise summary alert based on overall redundancy percentage."""
    redundancy_pct = metrics["redundancy_pct"]
    dup_pages = metrics["duplicate_pages"]
    dup_clusters = metrics["duplicate_clusters"]
    total_pages = metrics["total_pages"]

    if redundancy_pct >= 40.0:
        st.warning(
            f"**High Redundancy ({redundancy_pct}%):** Found {dup_pages} duplicate pages across "
            f"{dup_clusters} clusters out of {total_pages} total pages."
        )
    elif redundancy_pct > 15.0:
        st.info(
            f"**Moderate Redundancy ({redundancy_pct}%):** Found {dup_pages} duplicate pages across "
            f"{dup_clusters} clusters ({metrics['cross_pdf_duplicates']} cross-PDF, "
            f"{metrics['intra_pdf_duplicates']} intra-PDF)."
        )
    else:
        st.success(
            f"**Low Redundancy ({100 - redundancy_pct:.1f}% Unique):** Detected {dup_pages} duplicate pages "
            f"out of {total_pages} pages scanned."
        )


def _render_kpi_grid(metrics: dict):
    """Render the main totals and supporting detection statistics in readable cards."""
    st.subheader("Summary Metrics")
    redundancy_pct = metrics["redundancy_pct"]

    col_documents, col_pages = st.columns(2)
    col_documents.metric("PDF documents", f"{metrics['total_documents']:,}", border=True)
    col_pages.metric("Pages analyzed", f"{metrics['total_pages']:,}", border=True)

    col_unique, col_duplicate = st.columns(2)
    col_unique.metric(
        f"Unique pages · {100 - redundancy_pct:.1f}%",
        f"{metrics['unique_pages']:,}",
        border=True,
    )
    col_duplicate.metric(
        f"Duplicate pages · {redundancy_pct}%",
        f"{metrics['duplicate_pages']:,}",
        border=True,
    )

    st.caption("Detection details")
    col_clusters, col_cross_pdf = st.columns(2)
    col_clusters.metric("Duplicate clusters", f"{metrics['duplicate_clusters']:,}", border=True)
    col_cross_pdf.metric("Cross-PDF duplicates", f"{metrics['cross_pdf_duplicates']:,}", border=True)

    col_intra_pdf, col_filter_rate = st.columns(2)
    col_intra_pdf.metric("Within-PDF duplicates", f"{metrics['intra_pdf_duplicates']:,}", border=True)
    col_filter_rate.metric("Pairs filtered by pHash", f"{metrics['phash_filter_pct']}%", border=True)


def _render_charts(metrics: dict, docs_data: list, clusters_data: list):
    """Renders polished light-themed Plotly charts for composition, pages, funnel, and clusters."""
    st.subheader("Visual Analytics")
    theme = get_plotly_theme()
    redundancy_pct = metrics["redundancy_pct"]
    dup_pages = metrics["duplicate_pages"]

    col1, col2 = st.columns([1, 1.3])
    with col1:
        with st.container(border=True):
            st.markdown("**Page Breakdown**")
            donut_df = pd.DataFrame({
                "Category": ["Unique Pages", "Duplicate Pages"],
                "Count": [metrics["unique_pages"], dup_pages],
            })
            fig_donut = px.pie(
                donut_df,
                names="Category",
                values="Count",
                hole=0.64,
                color="Category",
                color_discrete_map={"Unique Pages": "#0f766e", "Duplicate Pages": "#e11d48"},
            )
            fig_donut.update_traces(
                textposition="inside",
                textinfo="percent+label",
                marker=dict(line=dict(color="#ffffff", width=3)),
                hovertemplate="<b>%{label}</b><br>Count: %{value} pages<br>Share: %{percent}<extra></extra>",
            )
            fig_donut.add_annotation(
                text=f"<b>{redundancy_pct}%</b><br><span style='font-size:11px; color:#64748b;'>Duplicate</span>",
                x=0.5,
                y=0.5,
                font_size=17,
                showarrow=False,
                font_color="#0f172a",
            )
            fig_donut.update_layout(**theme, height=300, showlegend=False)
            st.plotly_chart(fig_donut, use_container_width=True)

    with col2:
        with st.container(border=True):
            st.markdown("**Pages per Document**")
            doc_df = pd.DataFrame(docs_data)
            if not doc_df.empty:
                fig_bar = px.bar(
                    doc_df,
                    x="filename",
                    y="total_pages",
                    text="total_pages",
                    labels={"filename": "Document", "total_pages": "Pages"},
                    color_discrete_sequence=["#0d9488"],
                )
                fig_bar.update_traces(
                    textposition="outside",
                    hovertemplate="<b>%{x}</b><br>Pages: %{y}<extra></extra>",
                )
                fig_bar.update_layout(
                    **theme,
                    height=300,
                    xaxis=dict(title="", tickangle=-15, gridcolor="#f1f5f9"),
                    yaxis=dict(title="Pages", gridcolor="#f1f5f9"),
                )
                st.plotly_chart(fig_bar, use_container_width=True)

    col_funnel, col_clusters = st.columns(2)
    with col_funnel:
        with st.container(border=True):
            st.markdown("**Two-Tier Comparison Funnel**")
            fig_funnel = go.Figure(go.Funnel(
                y=[
                    "All candidate pairs",
                    "Avoided A-KAZE",
                    "A-KAZE verified",
                    "Duplicate pages",
                ],
                x=[
                    metrics["total_comparisons"],
                    max(0, metrics["total_comparisons"] - metrics["akaze_comparisons"]),
                    metrics["akaze_comparisons"],
                    dup_pages,
                ],
                textinfo="value+percent initial",
                marker=dict(color=["#0f172a", "#0f766e", "#f59e0b", "#e11d48"]),
            ))
            fig_funnel.update_layout(**theme, height=295)
            st.plotly_chart(fig_funnel, use_container_width=True)

    with col_clusters:
        with st.container(border=True):
            st.markdown("**Cluster Size Distribution**")
            sizes = [len([m for m in c["members"] if m["active"]]) for c in clusters_data]
            sizes = [s for s in sizes if s >= 2]
            if sizes:
                size_df = pd.Series(sizes).value_counts().sort_index().reset_index()
                size_df.columns = ["Pages per Cluster", "Clusters"]
                fig_hist = px.bar(
                    size_df,
                    x="Pages per Cluster",
                    y="Clusters",
                    text="Clusters",
                    color_discrete_sequence=["#1e293b"],
                )
                fig_hist.update_traces(
                    textposition="outside",
                    hovertemplate="Cluster Size: <b>%{x} pages</b><br>Count: %{y} clusters<extra></extra>",
                )
                fig_hist.update_layout(
                    **theme,
                    height=295,
                    xaxis=dict(tickmode="linear", dtick=1, gridcolor="#f1f5f9"),
                    yaxis=dict(gridcolor="#f1f5f9"),
                )
                st.plotly_chart(fig_hist, use_container_width=True)
            else:
                st.info("No active multi-page duplicate clusters.")


def _render_overlap_section(overlap: dict):
    """Renders cross-document overlap matrix and verdicts when 2+ PDFs exist."""
    st.divider()
    st.subheader("Cross-Document Overlap")
    st.caption("Shared Duplicate Pages / min(Pages A, Pages B) x 100")

    doc_names = overlap["doc_names"]
    if len(doc_names) <= 1:
        st.info("Upload 2 or more PDF files in a session to compare overlap across documents.")
        return

    with st.container(border=True):
        matrix_df = pd.DataFrame(overlap["matrix_rows"]).set_index("Document")
        fig_heat = px.imshow(
            matrix_df,
            labels=dict(x="Document B", y="Document A", color="Overlap %"),
            x=matrix_df.columns,
            y=matrix_df.index,
            text_auto=".1f",
            color_continuous_scale="Teal",
            aspect="auto",
        )
        fig_heat.update_layout(**get_plotly_theme(), height=330, xaxis=dict(tickangle=-15))
        st.plotly_chart(fig_heat, use_container_width=True)

        pair_details = overlap["pair_details"]
        if pair_details:
            st.markdown("**Pairwise Document Verdicts**")
            pair_df = pd.DataFrame(pair_details)
            pair_df.columns = ["Document A", "Document B", "Shared Pages", "Pages (A)", "Pages (B)", "Overlap %", "Verdict"]

            def _color_verdict(val):
                if val == "DUPLICATE":
                    return "background-color: #ffe4e6; color: #9f1239; font-weight: 600;"
                if val == "PARTIAL DUPLICATE":
                    return "background-color: #fef3c7; color: #92400e; font-weight: 600;"
                return "background-color: #dcfce7; color: #166534; font-weight: 600;"

            st.dataframe(pair_df.style.map(_color_verdict, subset=["Verdict"]), use_container_width=True, hide_index=True)


def _render_cluster_snapshots(session_id: int, clusters_data: list):
    """Renders previews for the first 3 active duplicate clusters."""
    top_clusters = [c for c in clusters_data if len([m for m in c["members"] if m["active"]]) >= 2][:3]
    if not top_clusters:
        return

    st.divider()
    st.subheader("Sample Duplicate Clusters")
    st.caption("On-demand page previews rendered from source PDFs in memory.")

    for cl in top_clusters:
        active_m = [m for m in cl["members"] if m["active"]]
        with st.expander(f"Cluster #{cl['cluster_index']} ({len(active_m)} pages)", expanded=True):
            cols = st.columns(min(4, len(active_m)))
            for i, m in enumerate(active_m[:4]):
                with cols[i]:
                    with st.container(border=True):
                        st.markdown(f"**{m['pdf_filename']}** (p.{m['page_number']})")
                        st.caption(f"Score: {m['similarity_score']:.1f}% · {m['match_stage']}")
                        file_path = resolve_pdf_path(m["pdf_path"], session_id, m["pdf_filename"])
                        if file_path:
                            try:
                                st.image(render_page_bytes(file_path, m["page_number"], dpi=100), use_container_width=True)
                            except Exception as e:
                                st.caption(f"Preview unavailable: {e}")
                        else:
                            st.caption("PDF file not found.")

    if st.button("View All Duplicate Clusters", type="primary"):
        navigate_to("Duplicate Clusters")


def render_dashboard_page(session_id: int):
    """Renders the session overview dashboard."""
    if not session_id:
        render_empty_showcase_state()
        return

    snapshot = load_session_snapshot(session_id)
    if not snapshot:
        st.error(f"Session #{session_id} was not found in the database.")
        render_empty_showcase_state()
        return

    session_info = snapshot["session"]
    metrics = snapshot["metrics"]
    docs_data = snapshot["documents"]
    clusters_data = snapshot["clusters"]

    st.markdown(
        f"""
        <div class="dashboard-hero">
            <div class="dashboard-hero-copy">
                <div class="dashboard-eyebrow">DOCULENS AI · SESSION #{session_info['id']}</div>
                <h1>Redundancy dashboard</h1>
                <p>Understand your document collection, review duplicate findings, and export an audit-ready report.</p>
                <div class="dashboard-session-meta">Created {escape(str(session_info['created_at']))}</div>
            </div>
            <div class="dashboard-status-pill">
                <span class="dashboard-status-dot"></span>
                {escape(str(session_info['status']))}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.caption("QUICK ACTIONS")
    act1, act2, act3, act4, act5 = st.columns(5)
    with act1:
        if st.button("Upload PDFs", use_container_width=True):
            navigate_to("Upload PDFs")
    with act2:
        if st.button(f"Inspect Clusters ({metrics['duplicate_clusters']})", type="primary", use_container_width=True):
            navigate_to("Duplicate Clusters")
    with act3:
        if st.button("Review Queue", use_container_width=True):
            navigate_to("Review Queue")
    with act4:
        if st.button("Export Report", use_container_width=True):
            navigate_to("Reports & Export")
    with act5:
        if st.button("Model Evaluation", use_container_width=True):
            navigate_to("Evaluation")

    _render_verdict_banner(metrics)
    _render_kpi_grid(metrics)
    st.divider()
    _render_charts(metrics, docs_data, clusters_data)
    _render_overlap_section(snapshot["overlap"])
    _render_cluster_snapshots(session_id, clusters_data)

    st.divider()
    st.subheader("Run Performance")
    t1, t2, t3, t4 = st.columns(4)
    t1.metric("Processing Time", f"{metrics['processing_time']} s", border=True)
    t2.metric("Throughput", f"{metrics['pages_per_sec']} pages/s", border=True)
    t3.metric("Temp Disk Used", "0 MB", border=True)
    t4.metric("Execution", "Multi-Core CPU", border=True)

    _render_evaluation_section()


def _render_evaluation_section():
    """Renders labeled benchmark accuracy metrics (Precision, Recall, F1, FPR) and confusion matrix."""
    st.divider()
    st.subheader("Model Evaluation & Accuracy Benchmark")
    st.caption(
        "Evaluates Precision, Recall, F1-Score, and False Positive Rate on 21 labeled ground-truth page pairs "
        "from assets/sample.pdf (10 duplicate pairs + 11 unique pairs)."
    )
    active_cfg: DedupConfig = st.session_state.get("config") or DedupConfig.from_preset("BALANCED")
    render_accuracy_benchmark_section(active_cfg, button_key="btn_dashboard_eval", show_section_header=False)
