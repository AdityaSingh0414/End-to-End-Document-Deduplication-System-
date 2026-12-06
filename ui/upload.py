"""Accept PDFs, run the shared deduplication pipeline, and save its results."""

import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
import streamlit as st

from config.settings import UPLOADS_DIR, DedupConfig
from database.db import get_db
from database.models import UploadSession, Document, PageRecord, DuplicateCluster, ClusterMember, MatchRecord
from core.pdf_processor import get_page_count
from core.fingerprint import process_page_worker
from core.pipeline import deduplicate_pages
from utils.file_utils import sanitize_filename, is_valid_pdf, format_file_size


class MockUploadedFile:
    """Wrapper to simulate a Streamlit uploaded file from a local path."""
    def __init__(self, file_path: str, name: str):
        self.name = name
        with open(file_path, "rb") as f:
            self._content = f.read()
        self.size = len(self._content)

    def getvalue(self) -> bytes:
        return self._content

    def getbuffer(self) -> bytes:
        return self._content


def render_upload_page(config: DedupConfig):
    """Render the PDF uploader and optional bundled-sample shortcut."""
    st.title("Upload PDFs")
    st.caption("Upload one or more PDF files to fingerprint pages in RAM and identify duplicate clusters.")

    sample_path = os.path.join(os.path.dirname(__file__), "..", "assets", "sample.pdf")
    if not os.path.exists(sample_path):
        sample_path = None

    col_main, col_side = st.columns([1.55, 1])

    with col_side:
        if sample_path:
            with st.container(border=True):
                st.markdown("**Quick Sample Archive**")
                st.caption("Run the pipeline immediately on the bundled 20-page PDF containing embedded duplicates.")
                if st.button("Analyze Sample PDF (20 pages)", type="primary", use_container_width=True):
                    demo_file = MockUploadedFile(sample_path, "sample_archive_20p.pdf")
                    run_pipeline([demo_file], config)
                    return

        with st.container(border=True):
            st.markdown("**Active Pipeline Profile**")
            st.markdown(
                f"- Preset: `{config.mode}`\n"
                f"- Render DPI: `{config.render_dpi}`\n"
                f"- pHash Range: `[{config.phash_duplicate_threshold}, {config.phash_reject_threshold}]`\n"
                f"- Lowe Ratio: `{config.lowe_ratio:.2f}`\n"
                f"- OCR Text: `{'Enabled' if config.enable_ocr else 'Disabled'}`"
            )

    with col_main:
        with st.container(border=True):
            st.markdown("**Upload Documents**")
            uploaded_files = st.file_uploader(
                "Drop PDF files here",
                type=["pdf"],
                accept_multiple_files=True,
                help="Source PDFs stay intact; only page hashes and A-KAZE descriptors are saved.",
            )

            if not uploaded_files:
                st.info("Select one or more PDF documents, or launch the 20-page sample run on the right.")
                return

            total_size = sum(f.size for f in uploaded_files)
            st.caption(f"{len(uploaded_files)} file(s) · Total size: {format_file_size(total_size)}")

            files_info = []
            for f in uploaded_files:
                is_valid, msg = is_valid_pdf(f.getvalue()[:1024])
                files_info.append({
                    "Filename": f.name,
                    "Size": format_file_size(f.size),
                    "Status": "Valid PDF" if is_valid else msg,
                })
            st.dataframe(files_info, use_container_width=True, hide_index=True)

            if st.button("Run Deduplication", type="primary", use_container_width=True):
                run_pipeline(uploaded_files, config)


def run_pipeline(uploaded_files, config: DedupConfig):
    """Save inputs, fingerprint pages, compare candidates, then persist clusters and metrics."""
    start_time = time.time()
    progress_bar = st.progress(0)
    status_text = st.empty()

    status_text.info("Creating upload session...")

    # Step 1: Initialize UploadSession in DB
    with get_db() as db:
        session = UploadSession(status="PROCESSING", total_documents=len(uploaded_files))
        db.add(session)
        db.flush()
        session_id = session.id

    session_upload_dir = UPLOADS_DIR / str(session_id)
    os.makedirs(session_upload_dir, exist_ok=True)

    # Step 2: Save original PDFs and enumerate pages
    status_text.info("Step 1/4: Enumerating PDF pages and creating database records...")
    doc_records = []
    page_task_args = []
    total_pages = 0

    with get_db() as db:
        session = db.query(UploadSession).filter(UploadSession.id == session_id).first()
        for f in uploaded_files:
            safe_name = sanitize_filename(f.name)
            dest_path = session_upload_dir / safe_name
            with open(dest_path, "wb") as out_file:
                out_file.write(f.getbuffer())

            try:
                page_cnt = get_page_count(str(dest_path))
            except Exception as e:
                st.warning(f"Failed to read {f.name}: {e}")
                continue

            doc = Document(
                session_id=session_id,
                filename=safe_name,
                file_path=str(dest_path),
                total_pages=page_cnt,
                file_size=f.size,
            )
            db.add(doc)
            db.flush()
            doc_records.append(doc)
            total_pages += page_cnt

            for page_num in range(1, page_cnt + 1):
                page_rec = PageRecord(
                    document_id=doc.id,
                    page_number=page_num,
                )
                db.add(page_rec)
                db.flush()
                # (page_id, pdf_path, page_number, dpi, akaze_size, max_descriptors, extract_text)
                page_task_args.append((
                    page_rec.id,
                    str(dest_path),
                    page_num,
                    config.render_dpi,
                    config.akaze_image_size,
                    config.max_akaze_descriptors,
                    config.enable_ocr,
                ))

        session.total_pages = total_pages
        db.commit()

    if not page_task_args:
        with get_db() as db:
            failed_sess = db.query(UploadSession).filter(UploadSession.id == session_id).first()
            if failed_sess:
                failed_sess.status = "FAILED"
                db.commit()
        st.error("No valid PDF pages found to process.")
        return

    # Step 3: Parallel In-Memory Fingerprinting via ProcessPoolExecutor
    status_text.info(f"Step 2/4: Fingerprinting {total_pages} pages in RAM (pHash + A-KAZE)...")
    workers = max(1, (os.cpu_count() or 2) - 1)
    processed_count = 0
    fingerprints_by_page_id = {}
    fingerprint_errors = []

    def _record_fingerprint(res):
        nonlocal processed_count
        processed_count += 1
        page_id = res["page_id"]
        fingerprints_by_page_id[page_id] = res

        if res.get("error"):
            fingerprint_errors.append(f"page {page_id}: {res['error']}")

        pct = int((processed_count / total_pages) * 45)  # 0% to 45%
        progress_bar.progress(min(45, pct))
        elapsed = max(0.1, time.time() - start_time)
        speed = processed_count / elapsed
        status_text.text(
            f"Extracting fingerprints: {processed_count}/{total_pages} pages | Speed: {speed:.1f} pages/sec | Workers: {workers}"
        )

    try:
        with ProcessPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(process_page_worker, arg) for arg in page_task_args]
            for future in as_completed(futures):
                _record_fingerprint(future.result())
    except Exception as pool_error:
        # Some sandboxes / Windows shells cannot spawn worker processes. The serial
        # path produces byte-identical fingerprints, so accuracy is unaffected.
        st.warning(f"Parallel fingerprinting unavailable ({pool_error}). Falling back to serial extraction.")
        fingerprints_by_page_id.clear()
        processed_count = 0
        for arg in page_task_args:
            _record_fingerprint(process_page_worker(arg))

    # Persist fingerprints to DB
    status_text.info("Saving fingerprints to database...")
    with get_db() as db:
        for page_id, fp in fingerprints_by_page_id.items():
            rec = db.query(PageRecord).filter(PageRecord.id == page_id).first()
            if rec:
                rec.phash = fp.get("phash") or ""
                rec.akaze_des = fp.get("akaze_des")
                shape = fp.get("akaze_shape", (0, 0))
                rec.akaze_rows = shape[0]
                rec.akaze_cols = shape[1]
                rec.extracted_text = fp.get("extracted_text") or ""
        db.commit()

    # Step 4: Candidate-pair selection + two-stage cascading comparison
    status_text.info("Step 3/4: Comparing candidate page pairs (pHash fast-filter + A-KAZE verification)...")
    page_records = []
    with get_db() as db:
        pages = (
            db.query(PageRecord)
            .filter(PageRecord.id.in_(list(fingerprints_by_page_id.keys())))
            .all()
        )
        for p in pages:
            fp_mem = fingerprints_by_page_id.get(p.id, {})
            page_records.append({
                "id": p.id,
                "phash": p.phash,
                "akaze_des": p.akaze_des,
                "akaze_shape": (p.akaze_rows, p.akaze_cols),
                "kps_pts": fp_mem.get("kps_pts"),
                "extracted_text": p.extracted_text or "",
                "doc_filename": p.document.filename if p.document else "",
                "page_num": p.page_number,
            })

    def _on_pairs_progress(done, total):
        pct = 45 + int((done / max(1, total)) * 40)  # 45% -> 85%
        progress_bar.progress(min(85, pct))
        status_text.text(f"Pairwise matching: {done}/{total} candidate pairs evaluated")

    pipeline_result = deduplicate_pages(
        page_records, config=config, progress_callback=_on_pairs_progress
    )

    clusters_list = pipeline_result["clusters"]
    matches_to_save = pipeline_result["matches"]
    stats = pipeline_result["stats"]
    total_comparisons = stats.get("exhaustive_pairs", 0)
    candidate_comparisons = stats.get("pairs_evaluated", 0)
    akaze_comparisons = stats.get("akaze_comparisons", 0)

    status_text.text(
        f"Pair selection: {candidate_comparisons}/{total_comparisons} pairs kept "
        f"({stats.get('pruning_ratio_pct', 0.0)}% pruned via {stats.get('method', 'n/a')}); "
        f"{len(matches_to_save)} duplicate pairs found."
    )

    # Step 5: Persisting results
    status_text.info("Step 4/4: Grouping clusters with Union-Find...")

    with get_db() as db:
        session = db.query(UploadSession).filter(UploadSession.id == session_id).first()

        # Save match records
        for m in matches_to_save:
            mr = MatchRecord(
                session_id=session_id,
                page_a_id=m["page_a_id"],
                page_b_id=m["page_b_id"],
                phash_distance=m["phash_distance"],
                akaze_matches=m["akaze_matches"],
                match_stage=m["match_stage"],
                similarity_score=m["similarity_score"],
                confidence=m["confidence"],
            )
            db.add(mr)

        # Save clusters and members
        for idx, member_ids in enumerate(clusters_list, start=1):
            cl = DuplicateCluster(session_id=session_id, cluster_index=idx)
            db.add(cl)
            db.flush()

            # Find matching metadata for each member within the cluster
            for pid in member_ids:
                # Find matching record with other members
                rec_meta = {"stage": "pHash", "dist": 0, "sim": 95.0, "conf": "HIGH", "matches": 0}
                for oth_id in member_ids:
                    if oth_id == pid:
                        continue
                    m_item = next(
                        (item for item in matches_to_save if (
                            (item["page_a_id"] == pid and item["page_b_id"] == oth_id) or
                            (item["page_b_id"] == pid and item["page_a_id"] == oth_id)
                        )),
                        None
                    )
                    if m_item:
                        rec_meta = {
                            "stage": m_item["match_stage"],
                            "dist": m_item["phash_distance"],
                            "sim": m_item["similarity_score"],
                            "conf": m_item["confidence"],
                            "matches": m_item["akaze_matches"],
                        }
                        break

                cm = ClusterMember(
                    cluster_id=cl.id,
                    page_id=pid,
                    match_stage=rec_meta["stage"],
                    phash_distance=rec_meta["dist"],
                    akaze_matches=rec_meta["matches"],
                    similarity_score=rec_meta["sim"],
                    confidence=rec_meta["conf"],
                    active=True,
                    review_status="PENDING",
                )
                db.add(cm)

        total_elapsed = time.time() - start_time
        session.status = "COMPLETED"
        session.processing_time = round(total_elapsed, 2)
        session.total_pages = len(page_records)
        session.total_comparisons = total_comparisons
        session.akaze_comparisons = akaze_comparisons
        db.commit()

    if fingerprint_errors:
        st.warning(
            f"{len(fingerprint_errors)} page(s) could not be fingerprinted and were skipped. "
            f"First error → {fingerprint_errors[0]}"
        )

    progress_bar.progress(100)
    status_text.success(
        f"Deduplication complete in {total_elapsed:.1f}s. Found {len(clusters_list)} duplicate clusters "
        f"({stats.get('pruning_ratio_pct', 0.0)}% of {total_comparisons:,} pairs pruned before deep matching)."
    )

    st.session_state["active_session_id"] = session_id
    st.session_state["pending_nav"] = "Dashboard"
    st.rerun()
