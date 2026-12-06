"""Present pending duplicate decisions one at a time for human verification."""

import streamlit as st
from database.db import get_db
from database.models import DuplicateCluster, PageRecord
from core.pdf_processor import render_page_bytes
from core.reviewer import get_review_queue, update_member_review_status, recalculate_clusters_for_session
from core.visual_evidence import generate_match_overlay
from utils.file_utils import resolve_pdf_path


def render_review_page(session_id: int):
    """Show a candidate beside its cluster reference and save the reviewer's decision."""
    st.title("Review Queue")
    st.caption("Verify borderline or pending duplicate candidates. Rejections automatically recalculate clusters and overlap metrics.")

    if not session_id:
        st.info("No active session selected. Upload documents under Upload PDFs or choose a session in the sidebar.")
        return

    queue = get_review_queue(session_id)

    if not queue:
        st.success("All items in this session have been reviewed.")
        return

    if "review_index" not in st.session_state or st.session_state["review_index"] >= len(queue):
        st.session_state["review_index"] = 0

    curr_idx = st.session_state["review_index"]
    item = queue[curr_idx]

    st.progress((curr_idx + 1) / len(queue), text=f"Queue Item {curr_idx + 1} of {len(queue)} · Cluster #{item['cluster_index']}")

    rep_member = None
    rep_filename = None
    rep_path = None
    rep_page_num = None
    with get_db() as db:
        cluster = db.query(DuplicateCluster).filter(DuplicateCluster.id == item["cluster_id"]).first()
        if cluster is not None:
            other_members = [m for m in cluster.members if m.id != item["member_id"] and m.active]
            rep_member = other_members[0] if other_members else None
            if rep_member:
                rep_page = db.query(PageRecord).filter(PageRecord.id == rep_member.page_id).first()
                if rep_page and rep_page.document is not None:
                    rep_filename = rep_page.document.filename
                    rep_path = rep_page.document.file_path
                    rep_page_num = rep_page.page_number

    if cluster is None or rep_member is None:
        st.session_state["review_index"] = 0
        st.rerun()

    col_a, col_b = st.columns(2)

    with col_a:
        with st.container(border=True):
            st.markdown("**Reference Page**")
            rep_path = resolve_pdf_path(rep_path, session_id, rep_filename) if rep_filename else None
            if rep_filename and rep_path:
                st.caption(f"{rep_filename} (Page {rep_page_num})")
                try:
                    img_a = render_page_bytes(rep_path, rep_page_num, dpi=130)
                    st.image(img_a, use_container_width=True)
                except Exception as e:
                    st.error(f"Render error: {e}")
            else:
                st.info("Sole active page in cluster.")

    with col_b:
        with st.container(border=True):
            st.markdown("**Candidate Duplicate**")
            st.caption(f"{item['pdf_filename']} (Page {item['page_number']})")
            cand_path = resolve_pdf_path(item["pdf_path"], session_id, item["pdf_filename"])
            if cand_path:
                try:
                    img_b = render_page_bytes(cand_path, item["page_number"], dpi=130)
                    st.image(img_b, use_container_width=True)
                except Exception as e:
                    st.error(f"Render error: {e}")
            else:
                st.error("Source PDF file not found.")

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Similarity", f"{item['similarity_score']:.1f}%", border=True)
    m2.metric("Confidence", item["confidence"], border=True)
    m3.metric("pHash Distance", item["phash_distance"], border=True)
    m4.metric("A-KAZE Matches", item["akaze_matches"], border=True)
    m5.metric("Stage", item["match_stage"], border=True)

    with st.expander("RANSAC Keypoint Match Overlay"):
        st.caption("Matched inlier keypoints connecting the Reference and Candidate pages.")
        if rep_path and cand_path:
            overlay_bytes, info = generate_match_overlay(rep_path, rep_page_num, cand_path, item["page_number"])
            if overlay_bytes:
                st.image(overlay_bytes, use_container_width=True)
                st.caption(
                    f"Inliers: {info.get('inlier_count', 0)} · Inlier ratio: {info.get('inlier_ratio', 0.0) * 100:.1f}%"
                )
            else:
                st.info("No geometric keypoint correspondences could be drawn for this pair.")
        else:
            st.info("Source PDF paths are unavailable for overlay rendering.")

    st.divider()
    b1, b2, b3 = st.columns(3)

    with b1:
        if st.button("Confirm Duplicate", type="primary", use_container_width=True):
            update_member_review_status(item["member_id"], "CONFIRMED_DUPLICATE")
            st.toast("Marked as confirmed duplicate.")
            st.rerun()

    with b2:
        if st.button("Not a Duplicate", use_container_width=True):
            update_member_review_status(item["member_id"], "NOT_DUPLICATE")
            recalculate_clusters_for_session(session_id)
            st.toast("Removed page from duplicate cluster.")
            st.rerun()

    with b3:
        if st.button("Skip", use_container_width=True):
            st.session_state["review_index"] = (curr_idx + 1) % len(queue)
            st.rerun()
