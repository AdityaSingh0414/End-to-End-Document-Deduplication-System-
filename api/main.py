"""
api/main.py
-----------
FastAPI REST API endpoints for the PDF Deduplication & Visual Redundancy Analyzer.

Endpoints:
----------
1. GET  /api/v1/health
   Health check endpoint and version telemetry.
2. POST /api/v1/compare-pages
   Directly compares two specific pages from uploaded PDFs and returns deep similarity metrics.
3. POST /api/v1/deduplicate
   Uploads one or multiple PDF archives and runs the end-to-end deduplication pipeline,
   returning clustered duplicate pages, overlap percentages, and KPI summaries.

Interactive OpenAPI Docs:
-------------------------
Run with:
    uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
Visit:
    http://localhost:8000/docs
"""

import os
import time
from datetime import datetime, timezone
from typing import List, Optional
import tempfile
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from config.settings import DedupConfig
from core.pdf_processor import get_page_count
from core.fingerprint import create_page_fingerprint
from core.matcher import compare_pages
from core.pipeline import deduplicate_pages
from core.metrics import calculate_overlap_matrix
from utils.file_utils import is_valid_pdf

# Initialize FastAPI App
app = FastAPI(
    title="PDF Deduplication & Visual Redundancy Intelligence API",
    description="Enterprise REST API for page-level visual redundancy detection, RANSAC verification, and multi-document clustering.",
    version="2.4.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Enable CORS for frontend integrations
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _write_temp_pdf(content: bytes) -> str:
    """Persists uploaded bytes to a uniquely-named temporary PDF and validates the magic bytes."""
    is_valid, message = is_valid_pdf(content)
    if not is_valid:
        raise HTTPException(status_code=400, detail=f"Invalid PDF upload: {message}")

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(content)
        return tmp.name



# --- Pydantic Data Models ---

class HealthResponse(BaseModel):
    """Fields returned by the API health check."""

    status: str = Field(..., example="healthy")
    service: str = Field(..., example="PDF Deduplication & Visual Redundancy API")
    version: str = Field(..., example="2.4.0")
    timestamp: str = Field(...)


class ComparePagesResponse(BaseModel):
    """Similarity decision and evidence for comparing one page from each of two PDFs."""

    is_duplicate: bool = Field(..., description="Binary duplicate decision")
    similarity_score: float = Field(..., description="0-100% composite similarity score")
    confidence: str = Field(..., description="Confidence rating: VERY HIGH, HIGH, MEDIUM, LOW")
    match_stage: str = Field(..., description="Detection tier: pHash, A-KAZE, or None")
    phash_distance: int = Field(..., description="Hamming distance between 64-bit DCT perceptual hashes")
    akaze_matches: int = Field(..., description="Good local feature keypoints passing Lowe's ratio test")
    ransac_inliers: int = Field(..., description="Number of geometrically coherent RANSAC inlier keypoints")
    text_similarity: float = Field(..., description="0-100% OCR text similarity score")
    text_verdict: str = Field(..., description="IDENTICAL_TEXT, SIMILAR_TEXT, DIFFERENT_TEXT, or NO_TEXT")
    explanation: List[str] = Field(..., description="Bullet breakdown of why the decision was made")


class ClusterMemberModel(BaseModel):
    """A document name and 1-based page number inside a duplicate cluster."""

    document_name: str
    page_number: int


class ClusterModel(BaseModel):
    """One batch deduplication cluster and its member pages."""

    cluster_id: int
    page_count: int
    members: List[ClusterMemberModel]


class DeduplicateResponse(BaseModel):
    """Summary, performance counters, and duplicate results for a batch request."""

    session_id: str
    execution_time_seconds: float
    total_documents: int
    total_pages: int
    unique_pages: int
    duplicate_pages: int
    redundancy_percentage: float
    duplicate_clusters_count: int
    total_comparisons: int = Field(0, description="Theoretical exhaustive pair count O(N^2)")
    candidate_comparisons: int = Field(0, description="Pairs that actually required a deep comparison")
    pruning_ratio_pct: float = Field(0.0, description="Percentage of pairs pruned before deep matching")
    clusters: List[ClusterModel]
    pairwise_verdicts: List[dict]


# --- API Routes ---

@app.get("/api/v1/health", response_model=HealthResponse, tags=["System Health"])
def health_check():
    """Returns system status, active service name, and ISO timestamp."""
    return {
        "status": "healthy",
        "service": "PDF Deduplication & Visual Redundancy API",
        "version": "2.4.0",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/", include_in_schema=False)
def root():
    """Redirects the API root to the interactive Swagger documentation."""
    return RedirectResponse(url="/docs")


@app.post("/api/v1/compare-pages", response_model=ComparePagesResponse, tags=["Pairwise Forensic Comparison"])
async def compare_two_pages(
    file_a: UploadFile = File(..., description="First PDF document"),
    page_a: int = Form(1, description="1-based page number in document A"),
    file_b: UploadFile = File(..., description="Second PDF document"),
    page_b: int = Form(1, description="1-based page number in document B"),
    mode: Optional[str] = Form("BALANCED", description="Profile preset: FAST, BALANCED, HIGH_ACCURACY"),
):
    """
    Directly compares two individual PDF pages.
    Runs 64-bit pHash, A-KAZE feature extraction, RANSAC homography, and OCR text evaluation in RAM.
    """
    config = DedupConfig.from_preset(mode)

    content_a = await file_a.read()
    content_b = await file_b.read()

    path_a = _write_temp_pdf(content_a)
    path_b = _write_temp_pdf(content_b)

    try:
        # Validate page indices against the real page counts.
        total_a = get_page_count(path_a)
        total_b = get_page_count(path_b)
        if page_a < 1 or page_a > total_a:
            raise HTTPException(status_code=400, detail=f"page_a ({page_a}) out of range (1..{total_a})")
        if page_b < 1 or page_b > total_b:
            raise HTTPException(status_code=400, detail=f"page_b ({page_b}) out of range (1..{total_b})")

        # Compute fingerprints in RAM
        fp_a = create_page_fingerprint(
            path_a, page_a, dpi=config.render_dpi, akaze_size=config.akaze_image_size, extract_text=config.enable_ocr
        )
        fp_b = create_page_fingerprint(
            path_b, page_b, dpi=config.render_dpi, akaze_size=config.akaze_image_size, extract_text=config.enable_ocr
        )

        return compare_pages(fp_a, fp_b, config=config)

    finally:
        # Clean up temporary files
        if os.path.exists(path_a):
            os.remove(path_a)
        if os.path.exists(path_b):
            os.remove(path_b)


@app.post("/api/v1/deduplicate", response_model=DeduplicateResponse, tags=["Document Batch Deduplication"])
async def deduplicate_documents(
    files: List[UploadFile] = File(..., description="One or more PDF documents to analyze"),
    mode: Optional[str] = Form("BALANCED", description="Operational preset: FAST, BALANCED, HIGH_ACCURACY"),
):
    """
    Batch deduplicates multiple PDF archives.
    Extracts fingerprints in RAM, applies candidate retrieval to prune comparisons,
    groups duplicate clusters via Union-Find, and computes document overlap matrix.
    """
    if not files:
        raise HTTPException(status_code=400, detail="At least one PDF file must be uploaded.")

    start_time = time.perf_counter()
    config = DedupConfig.from_preset(mode)

    temp_paths = []
    doc_metadata = []

    try:
        # 1. Ingest files (validated magic bytes + real page counts)
        for f in files:
            content = await f.read()
            path = _write_temp_pdf(content)
            temp_paths.append(path)

            doc_metadata.append({
                "filename": f.filename or f"document_{len(doc_metadata) + 1}.pdf",
                "path": path,
                "total_pages": get_page_count(path),
            })

        # 2. Extract in-memory page fingerprints
        page_records = []
        page_counter = 1

        for d in doc_metadata:
            for p_num in range(1, d["total_pages"] + 1):
                fp = create_page_fingerprint(
                    d["path"], p_num, dpi=config.render_dpi, akaze_size=config.akaze_image_size, extract_text=config.enable_ocr
                )
                page_records.append({
                    "id": page_counter,
                    "doc_filename": d["filename"],
                    "page_num": p_num,
                    "phash": fp["phash"],
                    "akaze_des": fp["akaze_des"],
                    "akaze_shape": fp["akaze_shape"],
                    "kps_pts": fp.get("kps_pts"),
                    "extracted_text": fp["extracted_text"],
                })
                page_counter += 1

        if not page_records:
            raise HTTPException(status_code=400, detail="Uploaded PDFs contain no readable pages.")

        # 3. Candidate retrieval + two-tier verification + Union-Find clustering
        pipeline_result = deduplicate_pages(page_records, config=config)
        clusters_raw = pipeline_result["clusters"]
        stats = pipeline_result["stats"]

        page_map = {p["id"]: p for p in page_records}

        clusters_formatted = []
        for c_idx, member_ids in enumerate(clusters_raw, start=1):
            members = []
            for mid in member_ids:
                p_info = page_map[mid]
                members.append(ClusterMemberModel(
                    document_name=p_info["doc_filename"],
                    page_number=p_info["page_num"],
                ))
            clusters_formatted.append(ClusterModel(
                cluster_id=c_idx,
                page_count=len(members),
                members=members,
            ))

        # 4. Aggregate metrics
        total_p = len(page_records)
        duplicate_p = sum(len(c.members) - 1 for c in clusters_formatted)
        unique_p = max(0, total_p - duplicate_p)
        redundancy_pct = round((duplicate_p / total_p * 100.0), 2) if total_p > 0 else 0.0

        clusters_data_for_matrix = [
            {"members": [
                {"pdf_filename": m.document_name, "page_number": m.page_number, "active": True}
                for m in c.members
            ]}
            for c in clusters_formatted
        ]

        overlap_res = calculate_overlap_matrix(
            [{"filename": d["filename"], "total_pages": d["total_pages"]} for d in doc_metadata],
            clusters_data_for_matrix,
        )

        elapsed = round(time.perf_counter() - start_time, 2)

        return DeduplicateResponse(
            session_id=f"sess_{int(time.time())}",
            execution_time_seconds=elapsed,
            total_documents=len(doc_metadata),
            total_pages=total_p,
            unique_pages=unique_p,
            duplicate_pages=duplicate_p,
            redundancy_percentage=redundancy_pct,
            duplicate_clusters_count=len(clusters_formatted),
            total_comparisons=stats.get("exhaustive_pairs", 0),
            candidate_comparisons=stats.get("pairs_evaluated", 0),
            pruning_ratio_pct=stats.get("pruning_ratio_pct", 0.0),
            clusters=clusters_formatted,
            pairwise_verdicts=overlap_res.get("pair_details", []),
        )

    finally:
        for p in temp_paths:
            if os.path.exists(p):
                os.remove(p)
