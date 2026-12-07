"""Streamlit entry point: initialize shared state, show navigation, and render one page."""

import os
from html import escape
import streamlit as st
from config.settings import DedupConfig
from database.db import init_db, get_db
from database.models import UploadSession, Document
from utils.file_utils import resolve_pdf_path
from ui.styles import inject_custom_css
from ui import (
    render_upload_page,
    render_dashboard_page,
    render_results_page,
    render_review_page,
    render_report_page,
    render_evaluation_page,
)


NAV_ITEMS = [
    "Dashboard",
    "Upload PDFs",
    "Duplicate Clusters",
    "Review Queue",
    "Reports & Export",
    "Evaluation",
    "Settings",
]


def init_app_state():
    """Initializes database, default config, active session, and repairs moved PDF paths."""
    init_db()
    if "config" not in st.session_state:
        st.session_state["config"] = DedupConfig.from_preset("BALANCED")

    with get_db() as db:
        docs = db.query(Document).all()
        needs_commit = False
        for doc in docs:
            if not os.path.exists(doc.file_path):
                resolved = resolve_pdf_path(doc.file_path, doc.session_id, doc.filename)
                if resolved:
                    doc.file_path = resolved
                    needs_commit = True
        if needs_commit:
            db.commit()

        if "active_session_id" not in st.session_state:
            best_sess = (
                db.query(UploadSession)
                .filter(UploadSession.status == "COMPLETED")
                .order_by(UploadSession.total_pages.desc(), UploadSession.id.desc())
                .first()
            )
            if not best_sess:
                best_sess = db.query(UploadSession).order_by(UploadSession.id.desc()).first()
            st.session_state["active_session_id"] = best_sess.id if best_sess else None


def render_settings_page():
    """Show the detection preset and tunable algorithm settings in the sidebar workflow."""
    st.title("Settings")
    st.caption("Configure perceptual hashing, A-KAZE matching thresholds, rasterization DPI, and OCR scoring.")

    cfg: DedupConfig = st.session_state["config"]

    preset_labels = {
        "BALANCED": "Balanced",
        "FAST": "Fast",
        "HIGH_ACCURACY": "High Accuracy",
    }
    label_to_mode = {v: k for k, v in preset_labels.items()}
    current_label = preset_labels.get(DedupConfig.normalize_mode(cfg.mode), "Balanced")

    with st.container(border=True):
        st.subheader("Detection Preset")
        selected_label = st.radio(
            "Preset profile",
            list(preset_labels.values()),
            index=list(preset_labels.values()).index(current_label),
            horizontal=True,
        )
        mode = label_to_mode[selected_label]
        if mode != DedupConfig.normalize_mode(cfg.mode):
            st.session_state["config"] = DedupConfig.from_preset(mode)
            st.session_state["cfg_version"] = st.session_state.get("cfg_version", 0) + 1
            st.toast(f"Switched preset to {selected_label}")
            st.rerun()

    cfg_ver = st.session_state.get("cfg_version", 0)

    st.subheader("Algorithm Parameters")
    col1, col2 = st.columns(2)

    with col1:
        with st.container(border=True):
            st.markdown("**Tier 1: Perceptual Hashing (pHash)**")
            cfg.phash_duplicate_threshold = st.slider(
                "pHash Duplicate Threshold (Hamming Distance)",
                min_value=4,
                max_value=16,
                value=cfg.phash_duplicate_threshold,
                key=f"phash_dup_{cfg_ver}",
                help="Hamming distances strictly below this value are accepted directly as duplicates.",
            )

            cfg.phash_reject_threshold = st.slider(
                "pHash Reject Threshold (Hamming Distance)",
                min_value=16,
                max_value=32,
                value=cfg.phash_reject_threshold,
                key=f"phash_rej_{cfg_ver}",
                help="Hamming distances above this value are rejected without running A-KAZE.",
            )

            cfg.render_dpi = st.select_slider(
                "Page Rasterization DPI",
                options=[100, 120, 150, 180, 200],
                value=cfg.render_dpi,
                key=f"render_dpi_{cfg_ver}",
                help="In-memory render resolution. 150 DPI balances speed and detail.",
            )

    with col2:
        with st.container(border=True):
            st.markdown("**Tier 2: A-KAZE & Geometric Verification**")
            cfg.lowe_ratio = st.slider(
                "Lowe's Ratio Threshold",
                min_value=0.50,
                max_value=0.80,
                value=cfg.lowe_ratio,
                step=0.01,
                key=f"lowe_ratio_{cfg_ver}",
                help="Nearest-neighbor distance ratio test. Lower values are stricter.",
            )

            cfg.min_akaze_matches = st.slider(
                "Minimum A-KAZE Matches",
                min_value=15,
                max_value=70,
                value=cfg.min_akaze_matches,
                key=f"min_akaze_{cfg_ver}",
                help="Minimum verified local keypoint matches required to flag a duplicate.",
            )

            cfg.max_akaze_descriptors = st.slider(
                "Max Descriptors per Page",
                min_value=300,
                max_value=1500,
                value=cfg.max_akaze_descriptors,
                step=100,
                key=f"max_desc_{cfg_ver}",
                help="Upper cap on stored A-KAZE descriptors per page.",
            )

    with st.container(border=True):
        c_ocr, c_btn = st.columns([3, 1])
        with c_ocr:
            cfg.enable_ocr = st.toggle(
                "Enable OCR / Selectable Text Similarity",
                value=cfg.enable_ocr,
                key=f"enable_ocr_{cfg_ver}",
                help="Extracts page text with PyMuPDF and includes text similarity in borderline checks.",
            )
        with c_btn:
            if st.button("Reset to Default Settings", use_container_width=True):
                st.session_state["config"] = DedupConfig.from_preset("BALANCED")
                st.session_state["cfg_version"] = st.session_state.get("cfg_version", 0) + 1
                st.toast("Settings reset to Balanced defaults.")
                st.rerun()


def main():
    """Build the dashboard shell, choose the active session, and dispatch the selected page."""
    st.set_page_config(
        page_title="PageSieve · Visual Document Deduplication",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    inject_custom_css()
    init_app_state()

    st.sidebar.markdown(
        """
        <div class="sidebar-brand">
            <div class="sidebar-brand-mark">PS</div>
            <div class="sidebar-brand-copy">
                <span>VISUAL DEDUPLICATION</span>
                <strong>PageSieve</strong>
            </div>
        </div>
        <div class="sidebar-tagline">In-memory redundancy workspace</div>
        """,
        unsafe_allow_html=True,
    )

    with get_db() as db:
        sessions = (
            db.query(UploadSession)
            .order_by(UploadSession.created_at.desc())
            .limit(20)
            .all()
        )
        session_options = {
            s.id: f"Session #{s.id} ({s.status}) - {s.total_pages or 0}p ({s.created_at.strftime('%m/%d %H:%M')})"
            for s in sessions
        }

    if session_options:
        st.sidebar.markdown('<div class="sidebar-section-label">ACTIVE SESSION</div>', unsafe_allow_html=True)
        curr_id = st.session_state.get("active_session_id")
        selected_session = st.sidebar.selectbox(
            "Active Session",
            options=list(session_options.keys()),
            format_func=lambda x: session_options.get(x, f"Session #{x}"),
            index=list(session_options.keys()).index(curr_id) if curr_id in session_options else 0,
            label_visibility="collapsed",
        )
        if selected_session != st.session_state.get("active_session_id"):
            st.session_state["active_session_id"] = selected_session
            st.rerun()

    with get_db() as db:
        has_20p = db.query(UploadSession).filter(UploadSession.total_pages >= 20).first()
        if has_20p and st.session_state.get("active_session_id") != has_20p.id:
            if st.sidebar.button("Load sample archive", use_container_width=True):
                st.session_state["active_session_id"] = has_20p.id
                st.session_state["pending_nav"] = "Dashboard"
                st.rerun()

    st.sidebar.markdown('<div class="sidebar-section-label">WORKSPACE</div>', unsafe_allow_html=True)

    # Apply programmatic navigation requests BEFORE instantiating nav_radio
    if "pending_nav" in st.session_state:
        target_nav = st.session_state.pop("pending_nav")
        if target_nav in NAV_ITEMS:
            st.session_state["nav_selection"] = target_nav
            st.session_state["nav_radio"] = target_nav

    if "nav_selection" not in st.session_state:
        st.session_state["nav_selection"] = "Dashboard" if st.session_state.get("active_session_id") else "Upload PDFs"

    current_nav = st.session_state.get("nav_selection", NAV_ITEMS[0])
    if current_nav not in NAV_ITEMS:
        current_nav = NAV_ITEMS[0]

    def on_nav_change():
        st.session_state["nav_selection"] = st.session_state["nav_radio"]

    if st.session_state.get("nav_radio") not in NAV_ITEMS:
        st.session_state["nav_radio"] = current_nav

    st.sidebar.radio(
        "Navigation",
        NAV_ITEMS,
        key="nav_radio",
        on_change=on_nav_change,
        label_visibility="collapsed",
    )

    nav_selection = st.session_state["nav_radio"]
    st.session_state["nav_selection"] = nav_selection

    cfg: DedupConfig = st.session_state["config"]
    mode_label = escape(DedupConfig.normalize_mode(cfg.mode).replace("_", " ").title())
    ocr_label = "Enabled" if cfg.enable_ocr else "Disabled"
    st.sidebar.markdown(
        f"""
        <div class="sidebar-section-label">DETECTION PROFILE</div>
        <div class="sidebar-config-card">
            <div class="sidebar-config-heading">
                <span class="sidebar-config-indicator"></span>
                <span>Active settings</span>
            </div>
            <div class="sidebar-profile-name">{mode_label}</div>
            <div class="sidebar-config-row">
                <span>pHash distance</span>
                <strong>{cfg.phash_duplicate_threshold}-{cfg.phash_reject_threshold}</strong>
            </div>
            <div class="sidebar-config-row">
                <span>A-KAZE ratio</span>
                <strong>{cfg.lowe_ratio:.2f}</strong>
            </div>
            <div class="sidebar-config-row">
                <span>Render quality</span>
                <strong>{cfg.render_dpi} DPI</strong>
            </div>
            <div class="sidebar-config-row">
                <span>Text analysis</span>
                <strong>{ocr_label}</strong>
            </div>
        </div>
        <div class="sidebar-footer">PAGESIEVE ENGINE <span>&middot;</span> LOCAL WORKSPACE</div>
        """,
        unsafe_allow_html=True,
    )

    active_id = st.session_state.get("active_session_id")

    try:
        if nav_selection == "Dashboard":
            render_dashboard_page(active_id)
        elif nav_selection == "Upload PDFs":
            render_upload_page(cfg)
        elif nav_selection == "Duplicate Clusters":
            render_results_page(active_id)
        elif nav_selection == "Review Queue":
            render_review_page(active_id)
        elif nav_selection == "Reports & Export":
            render_report_page(active_id)
        elif nav_selection == "Evaluation":
            render_evaluation_page(cfg)
        elif nav_selection == "Settings":
            render_settings_page()
    except Exception as exc:
        st.error(f"An error occurred while rendering '{nav_selection}': {exc}")
        st.exception(exc)


if __name__ == "__main__":
    main()
