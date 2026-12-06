"""Display duplicate clusters, review actions, visual evidence, and a graph view."""

import streamlit as st
import networkx as nx
import plotly.graph_objects as go
from core.metrics import load_session_snapshot
from core.pdf_processor import render_page_bytes
from core.reviewer import update_member_review_status, recalculate_clusters_for_session
from core.visual_evidence import generate_match_overlay
from utils.file_utils import resolve_pdf_path
from ui.styles import get_plotly_theme


def render_results_page(session_id: int):
    """Load a session snapshot and let users inspect, filter, and review its clusters."""
    st.title("Duplicate Clusters")
    st.caption("Inspect grouped duplicate pages side-by-side or explore the Union-Find cluster graph.")

    if not session_id:
        st.info("No active session selected. Upload documents under Upload PDFs or choose a session in the sidebar.")
        return

    snapshot = load_session_snapshot(session_id)
    if not snapshot:
        st.error("Session not found.")
        return

    cluster_items = []
    for c in snapshot["clusters"]:
        active_members = [m for m in c["members"] if m["active"]]
        if len(active_members) >= 2:
            docs = sorted({m["pdf_filename"] for m in active_members})
            cluster_items.append({
                "cluster_id": c["cluster_id"],
                "cluster_index": c["cluster_index"],
                "size": len(active_members),
                "scope": "Cross-PDF" if len(docs) > 1 else "Intra-PDF",
                "docs": docs,
                "members": active_members,
            })

    if not cluster_items:
        st.success("No duplicate clusters found in this session.")
        return

    f_col1, f_col2 = st.columns([1.8, 1])
    with f_col1:
        scope_filter = st.segmented_control(
            "Filter clusters",
            ["All", "Cross-PDF", "Intra-PDF"],
            default="All",
            selection_mode="single",
            label_visibility="collapsed",
        ) or "All"
    with f_col2:
        st.caption(f"Session #{session_id} · {len(cluster_items)} active clusters")

    visible_clusters = (
        cluster_items if scope_filter == "All"
        else [c for c in cluster_items if c["scope"] == scope_filter]
    )

    tab_clusters, tab_graph = st.tabs(["Cluster List", "Cluster Graph"])

    with tab_clusters:
        if not visible_clusters:
            st.info(f"No {scope_filter} clusters in this session.")
        for cl in visible_clusters:
            c_idx = cl["cluster_index"]
            c_size = cl["size"]
            with st.expander(
                f"Cluster #{c_idx} · {c_size} pages · {cl['scope']} ({', '.join(cl['docs'])})",
                expanded=(c_idx <= 2),
            ):
                cols = st.columns(min(3, c_size))
                for i, m in enumerate(cl["members"]):
                    with cols[i % len(cols)]:
                        with st.container(border=True):
                            st.markdown(f"**{m['pdf_filename']}** (Page {m['page_number']})")

                            pdf_path = resolve_pdf_path(m["pdf_path"], session_id, m["pdf_filename"])
                            if pdf_path:
                                try:
                                    img_bytes = render_page_bytes(pdf_path, m["page_number"], dpi=120)
                                    st.image(img_bytes, caption=f"Page {m['page_number']}", use_container_width=True)
                                except Exception as e:
                                    st.warning(f"Preview unavailable: {e}")
                            else:
                                st.warning("PDF source file not found on disk.")

                            st.markdown(
                                f"- **Stage:** `{m['match_stage']}`\n"
                                f"- **Similarity:** `{m['similarity_score']:.1f}%`\n"
                                f"- **pHash Dist:** `{m['phash_distance']}`\n"
                                f"- **A-KAZE Matches:** `{m['akaze_matches']}`\n"
                                f"- **Confidence:** `{m['confidence']}`\n"
                                f"- **Status:** `{m['review_status']}`"
                            )

                            with st.popover("Match reason"):
                                st.markdown(f"**Page {m['page_number']} decision notes:**")
                                if m["match_stage"] == "pHash":
                                    st.markdown(
                                        f"- pHash Hamming distance is {m['phash_distance']} (below duplicate threshold)\n"
                                        f"- Strong global layout similarity\n"
                                        f"- Confirmed directly at Tier 1"
                                    )
                                else:
                                    st.markdown(
                                        f"- pHash distance was {m['phash_distance']} (borderline window)\n"
                                        f"- A-KAZE found {m['akaze_matches']} matched keypoints\n"
                                        f"- Passed Lowe's ratio and RANSAC geometry check"
                                    )

                            btn_col1, btn_col2 = st.columns(2)
                            with btn_col1:
                                if st.button("Confirm", key=f"conf_{m['member_id']}", use_container_width=True):
                                    update_member_review_status(m["member_id"], "CONFIRMED_DUPLICATE")
                                    st.rerun()
                            with btn_col2:
                                if st.button("Reject", key=f"rej_{m['member_id']}", use_container_width=True):
                                    update_member_review_status(m["member_id"], "NOT_DUPLICATE")
                                    recalculate_clusters_for_session(session_id)
                                    st.rerun()

                if len(cl["members"]) >= 2 and st.checkbox(
                    "Show RANSAC Keypoint Match Overlay", key=f"overlay_cl_{c_idx}"
                ):
                    m_a, m_b = cl["members"][0], cl["members"][1]
                    path_a = resolve_pdf_path(m_a["pdf_path"], session_id, m_a["pdf_filename"])
                    path_b = resolve_pdf_path(m_b["pdf_path"], session_id, m_b["pdf_filename"])
                    if path_a and path_b:
                        overlay_bytes, info = generate_match_overlay(path_a, m_a["page_number"], path_b, m_b["page_number"])
                        if overlay_bytes:
                            st.image(
                                overlay_bytes,
                                caption=f"RANSAC Inliers: {info.get('inlier_count', 0)} ({info.get('inlier_ratio', 0.0) * 100:.1f}% ratio)",
                                use_container_width=True,
                            )
                        else:
                            st.info("Not enough keypoints found to draw a match overlay.")

    with tab_graph:
        st.subheader("Cluster Equivalence Graph")
        st.caption("Connected components produced by Union-Find clustering.")

        cluster_options = ["All Clusters"] + [f"Cluster #{c['cluster_index']}" for c in cluster_items]
        selected_option = st.selectbox("Filter by cluster", cluster_options)

        G = nx.Graph()
        active_clusters_to_graph = (
            cluster_items if selected_option == "All Clusters"
            else [c for c in cluster_items if f"Cluster #{c['cluster_index']}" == selected_option]
        )

        for cl in active_clusters_to_graph:
            members = cl["members"]
            for m in members:
                node_id = f"{m['pdf_filename']}\np.{m['page_number']}"
                G.add_node(node_id, cluster=cl["cluster_index"])

            for i in range(len(members)):
                for j in range(i + 1, len(members)):
                    m1, m2 = members[i], members[j]
                    u = f"{m1['pdf_filename']}\np.{m1['page_number']}"
                    v = f"{m2['pdf_filename']}\np.{m2['page_number']}"
                    G.add_edge(u, v, weight=m1["similarity_score"])

        if len(G.nodes) > 0:
            pos = nx.spring_layout(G, seed=42, k=0.8)

            edge_x, edge_y = [], []
            for edge in G.edges():
                x0, y0 = pos[edge[0]]
                x1, y1 = pos[edge[1]]
                edge_x.extend([x0, x1, None])
                edge_y.extend([y0, y1, None])

            edge_trace = go.Scatter(
                x=edge_x,
                y=edge_y,
                line=dict(width=1.5, color="#94a3b8"),
                hoverinfo="none",
                mode="lines",
            )

            node_x, node_y, node_text = [], [], []
            for node in G.nodes():
                x, y = pos[node]
                node_x.append(x)
                node_y.append(y)
                node_text.append(node)

            node_trace = go.Scatter(
                x=node_x,
                y=node_y,
                mode="markers+text",
                hoverinfo="text",
                text=node_text,
                textposition="top center",
                marker=dict(
                    showscale=True,
                    colorscale="Teal",
                    color=[G.nodes[node]["cluster"] for node in G.nodes()],
                    size=15,
                    colorbar=dict(thickness=14, title="Cluster"),
                    line=dict(width=2, color="#ffffff"),
                ),
            )

            fig_graph = go.Figure(
                data=[edge_trace, node_trace],
                layout=go.Layout(
                    **get_plotly_theme(),
                    showlegend=False,
                    hovermode="closest",
                    xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                    yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                    height=480,
                ),
            )
            st.plotly_chart(fig_graph, use_container_width=True)
        else:
            st.info("No graph nodes to display.")
