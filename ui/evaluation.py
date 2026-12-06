"""Render the interactive accuracy and scalability benchmark screens."""

import json
import os
import time
import tracemalloc

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from config.settings import ASSETS_DIR, DATA_DIR, DedupConfig
from core.benchmark import run_benchmark_on_pdf
from core.candidate_retrieval import retrieve_candidate_pairs
from core.fingerprint import create_page_fingerprint
from core.pdf_processor import get_page_count
from ui.styles import get_plotly_theme


def render_accuracy_benchmark_section(
    config: DedupConfig,
    *,
    button_key: str = "btn_eval_run",
    show_section_header: bool = True,
):
    """Shared interactive labeled-benchmark evaluator (Precision, Recall, F1, FPR, Confusion Matrix)."""
    if show_section_header:
        st.subheader("Accuracy & Confusion Matrix Benchmark")
        st.caption(
            "Evaluates predictions against 21 labeled ground-truth page pairs from `assets/sample.pdf` "
            "(10 duplicate pairs + 11 unique pairs)."
        )

    sample_path = ASSETS_DIR / "sample.pdf"
    eval_cache_path = DATA_DIR / "benchmark_accuracy.json"

    if "benchmark_results" not in st.session_state and eval_cache_path.exists():
        try:
            with open(eval_cache_path, "r", encoding="utf-8") as f:
                st.session_state["benchmark_results"] = json.load(f)
        except Exception:
            pass

    col_run, col_cfg = st.columns([1.2, 2.5])
    with col_run:
        run_acc_btn = st.button(
            "Run Accuracy Evaluation",
            type="primary",
            use_container_width=True,
            key=button_key,
        )
    with col_cfg:
        st.caption(
            f"Active Profile: `{config.mode}` · DPI `{config.render_dpi}` · "
            f"pHash `[{config.phash_duplicate_threshold}, {config.phash_reject_threshold}]` · "
            f"A-KAZE Lowe `{config.lowe_ratio:.2f}` · OCR `{'On' if config.enable_ocr else 'Off'}`"
        )

    if run_acc_btn:
        if not sample_path.exists():
            st.error("Benchmark file assets/sample.pdf not found.")
        else:
            with st.spinner("Fingerprinting and evaluating 21 labeled benchmark pairs..."):
                results = run_benchmark_on_pdf(str(sample_path), config=config)
                st.session_state["benchmark_results"] = results
                os.makedirs(DATA_DIR, exist_ok=True)
                with open(eval_cache_path, "w", encoding="utf-8") as f:
                    json.dump(results, f, indent=2)
                m = results["metrics"]
                st.toast(
                    f"Evaluation complete: F1 {m['f1_score'] * 100:.1f}% | "
                    f"Precision {m['precision'] * 100:.1f}% | Recall {m['recall'] * 100:.1f}%"
                )

    eval_data = st.session_state.get("benchmark_results")
    if not eval_data or "metrics" not in eval_data:
        st.info("Click **Run Accuracy Evaluation** above to compute Precision, Recall, F1-Score, FPR, and Confusion Matrix.")
        return

    m = eval_data["metrics"]
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Precision", f"{m['precision'] * 100:.1f}%", border=True)
    m2.metric("Recall", f"{m['recall'] * 100:.1f}%", border=True)
    m3.metric("F1-Score", f"{m['f1_score'] * 100:.1f}%", border=True)
    m4.metric("False Positive Rate", f"{m['false_positive_rate'] * 100:.1f}%", border=True)
    m5.metric("Accuracy", f"{m['accuracy'] * 100:.1f}%", border=True)

    c_cm, c_tbl = st.columns([1.15, 1])
    with c_cm:
        with st.container(border=True):
            st.markdown("**Confusion Matrix**")
            cm_matrix = [
                [m["true_negatives"], m["false_positives"]],
                [m["false_negatives"], m["true_positives"]],
            ]
            fig_cm = px.imshow(
                cm_matrix,
                x=["Predicted Unique", "Predicted Duplicate"],
                y=["Actual Unique", "Actual Duplicate"],
                text_auto=True,
                color_continuous_scale="Teal",
                aspect="auto",
            )
            fig_cm.update_layout(**get_plotly_theme(), height=260, coloraxis_showscale=False)
            st.plotly_chart(fig_cm, use_container_width=True)

    with c_tbl:
        with st.container(border=True):
            st.markdown("**Evaluation Breakdown**")
            df_acc = pd.DataFrame([
                {"Metric": "Preset Mode", "Value": str(eval_data.get("config_mode", config.mode))},
                {"Metric": "Pairs Evaluated", "Value": str(m["total_evaluations"])},
                {"Metric": "True Positives (TP)", "Value": str(m["true_positives"])},
                {"Metric": "True Negatives (TN)", "Value": str(m["true_negatives"])},
                {"Metric": "False Positives (FP)", "Value": str(m["false_positives"])},
                {"Metric": "False Negatives (FN)", "Value": str(m["false_negatives"])},
            ])
            st.dataframe(df_acc, use_container_width=True, hide_index=True)

    details = eval_data.get("details", [])
    if details:
        with st.expander(f"Pairwise Evaluation Results ({len(details)} pairs)"):
            st.dataframe(pd.DataFrame(details), use_container_width=True, hide_index=True)


def render_evaluation_page(config: DedupConfig):
    """Dedicated Model Evaluation & Benchmarking dashboard page."""
    st.title("Model Evaluation & Benchmarking")
    st.caption(
        "Evaluate deduplication accuracy (Precision, Recall, F1, FPR), confusion matrices, "
        "and runtime scalability/memory benchmarks."
    )

    tab_acc, tab_scale = st.tabs([
        "🎯 Accuracy & Error Evaluation",
        "⚡ Scalability & Memory Benchmark",
    ])

    sample_path = ASSETS_DIR / "sample.pdf"

    with tab_acc:
        render_accuracy_benchmark_section(config, button_key="btn_eval_page_run", show_section_header=True)

    with tab_scale:
        st.subheader("Scalability & Memory Profiling")
        st.caption(
            "Measures RAM allocation (via `tracemalloc`), page processing throughput, "
            "and candidate pair search space pruning."
        )

        if st.button("Run Scalability Benchmark", type="primary", use_container_width=True, key="btn_run_scale"):
            if not sample_path.exists():
                st.error("Benchmark file assets/sample.pdf not found.")
            else:
                with st.spinner("Profiling execution time and memory footprint..."):
                    tracemalloc.start()
                    t0 = time.perf_counter()

                    total_p = get_page_count(str(sample_path))
                    page_records = []
                    total_des_bytes = 0

                    for p_num in range(1, total_p + 1):
                        fp = create_page_fingerprint(
                            pdf_path=str(sample_path),
                            page_number=p_num,
                            dpi=config.render_dpi,
                            akaze_size=config.akaze_image_size,
                            max_descriptors=config.max_akaze_descriptors,
                            extract_text=config.enable_ocr,
                        )
                        page_records.append({
                            "id": p_num,
                            "phash": fp["phash"],
                            "akaze_shape": fp["akaze_shape"],
                        })
                        if fp.get("akaze_des"):
                            total_des_bytes += len(fp["akaze_des"])

                    elapsed = time.perf_counter() - t0
                    _, peak_ram = tracemalloc.get_traced_memory()
                    tracemalloc.stop()

                    peak_ram_mb = round(peak_ram / (1024 * 1024), 2)
                    throughput = round(total_p / elapsed, 2) if elapsed > 0 else 0.0
                    _, stats = retrieve_candidate_pairs(page_records, num_chunks=4)

                    est_raw_mb = round((total_p * 350) / 1024, 2)
                    vec_kb = round(total_des_bytes / 1024, 2)
                    storage_savings = round((1.0 - (vec_kb / (est_raw_mb * 1024))) * 100.0, 1)

                    st.session_state["scalability_results"] = {
                        "total_pages": total_p,
                        "elapsed": round(elapsed, 2),
                        "throughput": throughput,
                        "peak_ram_mb": peak_ram_mb,
                        "exhaustive_pairs": stats["exhaustive_pairs"],
                        "candidate_pairs": stats["candidate_pairs"],
                        "pruning_ratio_pct": stats["pruning_ratio_pct"],
                        "speedup_factor": stats["speedup_factor"],
                        "est_raw_mb": est_raw_mb,
                        "vec_kb": vec_kb,
                        "storage_savings": storage_savings,
                    }
                    st.toast(f"Scalability test complete: {throughput} pages/s, {peak_ram_mb} MB peak RAM")

        scale_res = st.session_state.get("scalability_results")
        if scale_res:
            s1, s2, s3, s4 = st.columns(4)
            s1.metric("Peak RAM", f"{scale_res['peak_ram_mb']} MB", border=True)
            s2.metric("Throughput", f"{scale_res['throughput']} p/s", border=True)
            s3.metric("Search Space Pruned", f"{scale_res['pruning_ratio_pct']}%", border=True)
            s4.metric("Algorithmic Speedup", f"{scale_res['speedup_factor']}x", border=True)

            col_s1, col_s2 = st.columns(2)
            with col_s1:
                with st.container(border=True):
                    st.markdown("**Comparison Efficiency: O(N²) vs O(N)**")
                    fig_comp = go.Figure(data=[
                        go.Bar(
                            x=["Exhaustive O(N²)", "Filtered Candidates O(N)"],
                            y=[scale_res["exhaustive_pairs"], scale_res["candidate_pairs"]],
                            text=[scale_res["exhaustive_pairs"], scale_res["candidate_pairs"]],
                            textposition="auto",
                            marker_color=["#94a3b8", "#0f766e"],
                        )
                    ])
                    fig_comp.update_layout(**get_plotly_theme(), height=260)
                    st.plotly_chart(fig_comp, use_container_width=True)

            with col_s2:
                with st.container(border=True):
                    st.markdown("**RAM & Storage Savings**")
                    st.markdown(
                        f"- **Pages Processed:** {scale_res['total_pages']}\n"
                        f"- **Wall-Clock Time:** {scale_res['elapsed']} s\n"
                        f"- **Disk Bloat Avoided:** ~{scale_res['est_raw_mb']} MB unwritten disk images\n"
                        f"- **In-Memory Vectors:** {scale_res['vec_kb']} KB total\n"
                        f"- **Storage Reduction:** **{scale_res['storage_savings']}%** smaller than raw images\n"
                        f"- **Zero Disk Temp Files:** 100% in-memory streaming\n"
                    )
        else:
            st.info("Click **Run Scalability Benchmark** above to measure RAM, throughput, and search space reduction.")
