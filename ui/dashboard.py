"""Render session KPIs, architecture pipeline telemetry, visual analytics, and evaluation."""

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
from core.visual_evidence import generate_match_overlay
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
    st.subheader("System Architecture")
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


def _render_pipeline_strip(metrics: dict):
    """Shows the 4-stage DocuLens AI architecture alongside live telemetry from the active session."""
    total_pages = metrics["total_pages"]
    total_comps = metrics["total_comparisons"]
    akaze_comps = metrics["akaze_comparisons"]
    filter_pct = metrics["phash_filter_pct"]
    clusters = metrics["duplicate_clusters"]
    est_raw_mb = round((total_pages * 350) / 1024, 1)

    st.markdown(
        f"""
        <div class="pipeline-strip">
            <div class="pipeline-node">
                <div class="pipeline-step-kicker">STAGE 01 · INGEST</div>
                <div class="pipeline-step-title">PyMuPDF RAM Stream</div>
                <div class="pipeline-step-stat">{total_pages:,} pages rendered · ~{est_raw_mb} MB disk saved</div>
            </div>
            <div class="pipeline-node">
                <div class="pipeline-step-kicker">STAGE 02 · TIER 1 SIEVE</div>
                <div class="pipeline-step-title">64-Bit DCT pHash</div>
                <div class="pipeline-step-stat">{filter_pct}% of {total_comps:,} pairs filtered in O(1)</div>
            </div>
            <div class="pipeline-node">
                <div class="pipeline-step-kicker">STAGE 03 · TIER 2 PROOF</div>
                <div class="pipeline-step-title">A-KAZE + RANSAC + Text</div>
                <div class="pipeline-step-stat">{akaze_comps:,} borderline pairs verified</div>
            </div>
            <div class="pipeline-node">
                <div class="pipeline-step-kicker">STAGE 04 · GRAPH</div>
                <div class="pipeline-step-title">Union-Find (DSU)</div>
                <div class="pipeline-step-stat">{clusters:,} connected duplicate clusters</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_kpi_grid(metrics: dict):
    """Renders two crisp 4-column rows of bordered KPI metric cards."""
    st.subheader("Executive Metrics")
    redundancy_pct = metrics["redundancy_pct"]

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("PDF Documents", f"{metrics['total_documents']:,}", border=True)
    k2.metric("Pages Analyzed", f"{metrics['total_pages']:,}", border=True)
    k3.metric("Unique Pages", f"{metrics['unique_pages']:,}", f"{100 - redundancy_pct:.1f}% unique", border=True)
    k4.metric("Duplicate Pages", f"{metrics['duplicate_pages']:,}", f"{redundancy_pct}% redundant", border=True)

    k5, k6, k7, k8 = st.columns(4)
    k5.metric("Duplicate Clusters", f"{metrics['duplicate_clusters']:,}", border=True)
    k6.metric("Cross-PDF Duplicates", f"{metrics['cross_pdf_duplicates']:,}", border=True)
    k7.metric("Within-PDF Duplicates", f"{metrics['intra_pdf_duplicates']:,}", border=True)
    k8.metric("Tier 1 Filter Rate", f"{metrics['phash_filter_pct']}%", "pHash pruned", border=True)


def _render_charts(metrics: dict, docs_data: list, clusters_data: list, matches_data: list, cfg: DedupConfig):
    """Renders 4 engineering-grade Plotly visualizations including threshold boundary analysis."""
    st.subheader("Visual Analytics & Algorithmic Insights")
    theme = get_plotly_theme()
    redundancy_pct = metrics["redundancy_pct"]
    dup_pages = metrics["duplicate_pages"]

    col1, col2 = st.columns([1, 1.3])
    with col1:
        with st.container(border=True):
            st.markdown("**Corpus Page Composition**")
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
            if matches_data:
                st.markdown("**Decision Boundary: pHash Distance vs. Similarity %**")
                m_df = pd.DataFrame(matches_data)
                m_df["Pair"] = (
                    m_df["document_a"] + " p." + m_df["page_a"].astype(str)
                    + " ↔ " + m_df["document_b"] + " p." + m_df["page_b"].astype(str)
                )
                fig_scatter = px.scatter(
                    m_df,
                    x="phash_distance",
                    y="similarity_score",
                    color="match_stage",
                    symbol="confidence",
                    hover_name="Pair",
                    hover_data={"akaze_matches": True, "confidence": True, "match_stage": True},
                    labels={
                        "phash_distance": "pHash Hamming Distance (lower = more similar)",
                        "similarity_score": "Similarity %",
                        "match_stage": "Tier",
                    },
                    color_discrete_map={"pHash": "#0f766e", "A-KAZE": "#f59e0b"},
                )
                fig_scatter.add_vline(
                    x=cfg.phash_duplicate_threshold,
                    line_dash="dash",
                    line_color="#64748b",
                    annotation_text=f"Tier 1 cutoff ({cfg.phash_duplicate_threshold})",
                    annotation_position="top right",
                )
                fig_scatter.update_traces(marker=dict(size=10, line=dict(width=1, color="#ffffff")))
                fig_scatter.update_layout(
                    **theme,
                    height=300,
                    xaxis=dict(gridcolor="#f1f5f9"),
                    yaxis=dict(range=[50, 105], gridcolor="#f1f5f9"),
                )
                st.plotly_chart(fig_scatter, use_container_width=True)
            else:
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
                else:
                    st.info("No match records to plot yet.")

    col_funnel, col_clusters = st.columns(2)
    with col_funnel:
        with st.container(border=True):
            st.markdown("**Two-Tier Comparison Funnel**")
            fig_funnel = go.Figure(go.Funnel(
                y=[
                    "All Candidate Pairs O(N²)",
                    "Filtered by Tier 1 (pHash)",
                    "Deep Tier 2 (A-KAZE + RANSAC)",
                    "Confirmed Duplicate Pages",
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
            if len(docs_data) > 1:
                st.markdown("**Pages per Document**")
                doc_df = pd.DataFrame(docs_data)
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
                    height=295,
                    xaxis=dict(title="", tickangle=-15, gridcolor="#f1f5f9"),
                    yaxis=dict(title="Pages", gridcolor="#f1f5f9"),
                )
                st.plotly_chart(fig_bar, use_container_width=True)
            else:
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
    """Renders previews for top duplicate clusters plus an interactive RANSAC proof spotlight."""
    top_clusters = [c for c in clusters_data if len([m for m in c["members"] if m["active"]]) >= 2][:3]
    if not top_clusters:
        return

    st.divider()
    st.subheader("Forensic Duplicate Spotlight")
    st.caption("On-demand page previews streamed directly from PDF bytes in RAM — zero temp images on disk.")

    first_active = [m for m in top_clusters[0]["members"] if m["active"]]
    if len(first_active) >= 2 and st.checkbox(
        f"Show Live RANSAC Geometric Proof (Cluster #{top_clusters[0]['cluster_index']})",
        key="dash_ransac_proof",
    ):
        m_a, m_b = first_active[0], first_active[1]
        path_a = resolve_pdf_path(m_a["pdf_path"], session_id, m_a["pdf_filename"])
        path_b = resolve_pdf_path(m_b["pdf_path"], session_id, m_b["pdf_filename"])
        if path_a and path_b:
            with st.container(border=True):
                overlay_bytes, info = generate_match_overlay(
                    path_a, m_a["page_number"], path_b, m_b["page_number"]
                )
                if overlay_bytes:
                    st.image(
                        overlay_bytes,
                        caption=(
                            f"RANSAC Homography Correspondence: {m_a['pdf_filename']} p.{m_a['page_number']} ↔ "
                            f"{m_b['pdf_filename']} p.{m_b['page_number']} | "
                            f"{info.get('inlier_count', 0)} verified inliers "
                            f"({info.get('inlier_ratio', 0.0) * 100:.1f}% ratio)"
                        ),
                        use_container_width=True,
                    )
                else:
                    st.info("Not enough visual keypoints found to draw a geometric overlay.")

    for cl in top_clusters:
        active_m = [m for m in cl["members"] if m["active"]]
        with st.expander(f"Cluster #{cl['cluster_index']} ({len(active_m)} pages)", expanded=(cl["cluster_index"] == 1)):
            cols = st.columns(min(4, len(active_m)))
            for i, m in enumerate(active_m[:4]):
                with cols[i]:
                    with st.container(border=True):
                        st.markdown(f"**{m['pdf_filename']}** (p.{m['page_number']})")
                        st.caption(
                            f"Score: {m['similarity_score']:.1f}% · {m['match_stage']} · "
                            f"pHash Δ={m['phash_distance']}"
                        )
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

    snapshot = load_session_snapshot(session_id, include_matches=True)
    if not snapshot:
        st.error(f"Session #{session_id} was not found in the database.")
        render_empty_showcase_state()
        return

    session_info = snapshot["session"]
    metrics = snapshot["metrics"]
    docs_data = snapshot["documents"]
    clusters_data = snapshot["clusters"]
    matches_data = snapshot["matches"]
    active_cfg: DedupConfig = st.session_state.get("config") or DedupConfig.from_preset("BALANCED")

    est_raw_mb = round((metrics["total_pages"] * 350) / 1024, 1)

    st.markdown(
        f"""
        <div class="dashboard-hero">
            <div class="dashboard-hero-copy">
                <div class="dashboard-eyebrow">DOCULENS AI · SESSION #{session_info['id']}</div>
                <h1>Visual Redundancy Overview</h1>
                <p>Dual-tier in-memory document deduplication combining 64-bit DCT pHash, A-KAZE local descriptors, RANSAC homography verification, and Union-Find clustering.</p>
                <div class="dashboard-session-meta">Created {escape(str(session_info['created_at']))}</div>
                <div class="hero-chip-row">
                    <span class="hero-chip">Redundancy: {metrics['redundancy_pct']}%</span>
                    <span class="hero-chip">Tier-1 Pruned: {metrics['phash_filter_pct']}%</span>
                    <span class="hero-chip">Disk Bloat Avoided: ~{est_raw_mb} MB</span>
                    <span class="hero-chip">OCR Text: {'On' if active_cfg.enable_ocr else 'Off'}</span>
                </div>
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
    _render_pipeline_strip(metrics)
    st.divider()
    _render_charts(metrics, docs_data, clusters_data, matches_data, active_cfg)
    _render_overlap_section(snapshot["overlap"])
    _render_cluster_snapshots(session_id, clusters_data)

    st.divider()
    st.subheader("Run Performance & Resource Footprint")
    t1, t2, t3, t4 = st.columns(4)
    t1.metric("Processing Time", f"{metrics['processing_time']} s", border=True)
    t2.metric("Throughput", f"{metrics['pages_per_sec']} pages/s", border=True)
    t3.metric("Temp Disk Used", "0 MB", f"~{est_raw_mb} MB saved", border=True)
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
