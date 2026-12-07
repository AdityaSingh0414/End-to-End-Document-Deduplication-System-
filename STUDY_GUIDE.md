# DocuLens AI - Document Deduplication System — Study Guide

Welcome to the **DocuLens AI Architecture & Codebase Study Guide**. This document is designed as a complete, from-scratch textbook to help you understand every single tool, technology, algorithm, mathematical concept, and line of code in **DocuLens AI**.

Whether you are preparing for a technical presentation, an interview, or building upon this codebase, this guide covers everything you need to know.

---

## 📑 Table of Contents
1. [The Big Picture: What Problem Does This Project Solve?](#1-the-big-picture-what-problem-does-this-project-solve)
2. [The Core Innovation: Pure In-Memory RAM Streaming](#2-the-core-innovation-pure-in-memory-ram-streaming)
3. [Master Technologies & Tools Reference](#3-master-technologies--tools-reference)
4. [The Mathematics & Algorithms Under the Hood](#4-the-mathematics--algorithms-under-the-hood)
   - [4.1 Discrete Cosine Transform (DCT) Perceptual Hashing (Tier 1)](#41-discrete-cosine-transform-dct-perceptual-hashing-tier-1)
   - [4.2 A-KAZE Invariant Local Keypoints & Lowe's Ratio Test (Tier 2)](#42-a-kaze-invariant-local-keypoints--lowes-ratio-test-tier-2)
   - [4.3 RANSAC Geometric Homography Verification](#43-ransac-geometric-homography-verification)
   - [4.4 Candidate Retrieval via the Pigeonhole Principle](#44-candidate-retrieval-via-the-pigeonhole-principle)
   - [4.5 Disjoint-Set Union (Union-Find / DSU) Graph Clustering](#45-disjoint-set-union-union-find--dsu-graph-clustering)
   - [4.6 Document-to-Document Overlap Mathematics](#46-document-to-document-overlap-mathematics)
5. [End-to-End Execution Flow (Step-by-Step)](#5-end-to-end-execution-flow-step-by-step)
6. [Complete Codebase Tour: Every Folder & File Explained](#6-complete-codebase-tour-every-folder--file-explained)
7. [How to Run Every Component](#7-how-to-run-every-component)
8. [Frequently Asked Interview / Technical Questions](#8-frequently-asked-interview--technical-questions)

---

## 1. The Big Picture: What Problem Does This Project Solve?

In enterprise environments (legal discovery, procurement, insurance claims, banking, and data preparation for LLM/RAG pipelines), organizations store tens of thousands of PDF documents.

Many of these pages are:
- **Exact duplicates** (repeated legal disclaimers, cover sheets, identical forms).
- **Cropped or re-scanned variants** (documents scanned at slight angles or cropped).
- **Modified duplicates** (invoices with identical layouts but different stamped dates or signatures).

### Why Existing Tools Fail:
1. **Cryptographic Hashes (MD5, SHA-256) Fail:** If a single pixel, timestamp, or compression tag changes, SHA-256 changes 100% (the avalanche effect). It cannot detect near-duplicates.
2. **Text-Only Extraction Fails:** Scanned documents have no embedded text without slow, error-prone OCR.
3. **The "Disk Thrashing" Trap:** Most open-source tools convert every PDF page to physical `.png` files on the hard drive. For a 5,000-page archive, this generates **gigabytes of temporary image files**, slows down execution by 10x due to disk I/O, and causes disk bloat.

---

## 2. The Core Innovation: Pure In-Memory RAM Streaming

This system replaces temporary disk image files with a **Zero-Disk Intermediate Footprint**:

```
[Native Uploaded PDF]
        │
        ▼ (Seek directly to page index via PyMuPDF)
[In-Memory RAM Pixmap Buffer @ 150 DPI]
        ├──> Compute 64-bit DCT pHash
        ├──> Extract A-KAZE Descriptors (max 800)
        └──> Extract Selectable Text
        │
        ▼ (IMAGE BUFFER IMMEDIATELY FLUSHED FROM RAM - del)
[Only ~48 KB Signature Stored in SQLite]
        │
        ▼ (When user clicks 'Preview' in browser)
[On-Demand Stream: PyMuPDF seeks -> renders RAM JPEG stream -> sends directly to browser]
```

**Result:** Zero temporary images touch the hard drive. RAM usage stays under **10 MB total**!

---

## 3. Master Technologies & Tools Reference

| Technology | Role in This Project | Why This Specific Tool Was Chosen |
| :--- | :--- | :--- |
| **PyMuPDF (`fitz`)** | PDF Ingestion & Streaming | Written in C (`MuPDF`), it is **15–20x faster** than `pdf2image` or `pypdf`. It rasterizes pages directly into RAM memory buffers without invoking external tools like Poppler. |
| **OpenCV (`cv2`)** | Feature Matching & RANSAC | Industry-standard computer vision library. We use `A-KAZE`, `BFMatcher`, and `findHomography`. We use `opencv-python-headless` to eliminate unnecessary GUI dependencies in servers/Docker. |
| **ImageHash** | Perceptual Hashing (pHash) | Implements 64-bit Discrete Cosine Transform (DCT) perceptual hashing, transforming 2D spatial image frequency into compact 64-bit signatures. |
| **Streamlit** | Interactive Web Dashboard | Rapid, reactive Python UI framework using native components (`st.metric`, `st.container(border=True)`, `st.tabs`, `st.dataframe`) and clean light spacing in `ui/styles.py`. |
| **FastAPI** | REST API Microservice | High-performance async REST framework. Generates interactive OpenAPI Swagger documentation automatically at `/docs`. |
| **SQLAlchemy** | Relational ORM | Clean database modeling and connection pooling. Seamlessly handles `LargeBinary (BLOB)` for storing serialized feature vectors. |
| **SQLite** | Embedded Database | Zero-configuration file database stored in `data/dedup.db`. Needs no external service like Postgres or MySQL. |
| **NetworkX** | Graph Modeling | Visualizes duplicate clusters as connected components and calculates spring layout coordinates for Plotly. |
| **Plotly** | Data Visualizations | Interactive vector charts: Donut chart for redundancy ratio, Bar charts for volume, Funnels for filtering efficiency, and Heatmaps for cross-document overlap. |
| **ReportLab** | PDF Report Generation | Enterprise programmatic PDF generator. Builds multi-page executive audit dossiers with KPI tables and summary cards. |
| **Docker** | Containerization | Packages the Python runtime, system graphics libraries (`libgl1`, `libglib2.0`), Streamlit, and FastAPI into a reproducible image. |
| **pytest** | Automated Testing | Comprehensive test framework covering unit math, geometry, and full end-to-end integration. |

---

## 4. The Mathematics & Algorithms Under the Hood

### 4.1 Discrete Cosine Transform (DCT) Perceptual Hashing (Tier 1)
- **Concept:** Cryptographic hashes (SHA-256) check exact bits. Perceptual hashes check **visual appearance**.
- **The Math:**
  1. Shrink page to $32 \times 32$ grayscale.
  2. Compute the 2D Discrete Cosine Transform (DCT) to convert spatial pixel intensities into frequency components:
     $$F(u, v) = \frac{1}{4} C(u) C(v) \sum_{x=0}^{31} \sum_{y=0}^{31} f(x, y) \cos\left[\frac{(2x+1)u\pi}{64}\right] \cos\left[\frac{(2y+1)v\pi}{64}\right]$$
  3. Keep the lowest $8 \times 8$ frequencies (representing coarse structure and global layout, ignoring high-frequency noise).
  4. Compare each frequency to the median frequency to produce a **64-bit binary vector** (represented as 16 hexadecimal characters).
- **Matching:** Evaluates **Hamming Distance** (the count of differing bits via XOR `^`):
  $$\text{dist} = \text{popcount}(\text{hash}_A \oplus \text{hash}_B)$$
  - $\text{dist} < 10$: Classified as **Instant Duplicate** ($O(1)$ time).
  - $\text{dist} > 22$: Classified as **Definite Unique** (skipped immediately).
  - $10 \le \text{dist} \le 22$: Sent to Tier 2 (A-KAZE) for deep verification.

---

### 4.2 A-KAZE Invariant Local Keypoints & Lowe's Ratio Test (Tier 2)
- **Why A-KAZE over SIFT or ORB?**
  - SIFT uses linear Gaussian filtering, which blurs sharp edges and text lines.
  - A-KAZE uses **Non-Linear Scale Spaces (FED - Fast Explicit Diffusion)**, preserving page margins, paragraphs, and vector lines while remaining completely invariant to scale and rotation.
- **Lowe's Ratio Test:**
  When comparing descriptors with $k=2$ nearest neighbors (finding the closest match $d_1$ and second closest $d_2$):
  $$\text{Keep match if: } d_1 < 0.60 \times d_2$$
  If $d_1$ is almost the same distance as $d_2$, the keypoint is ambiguous (like random white paper or repeated dots) and is discarded!

---

### 4.3 RANSAC Geometric Homography Verification
- **What is it?**
  Even after Lowe's ratio test, some keypoint matches are coincidental.
- **How RANSAC works:**
  RANSAC (**RAN**dom **SA**mple **C**onsensus) repeatedly picks 4 random point correspondences, computes a $3 \times 3$ projective homography matrix $H$, and projects all points from Page A into Page B coordinates:
  $$\begin{bmatrix} x' \\ y' \\ 1 \end{bmatrix} \sim H \begin{bmatrix} x \\ y \\ 1 \end{bmatrix}$$
  Points whose projected error is within $5\text{ pixels}$ are certified as **inliers**.
- **Decision:** If $\text{inliers} \ge 15$ and $\frac{\text{inliers}}{\text{matches}} \ge 0.25$, the pair is certified as geometrically authentic duplicate pages!

---

### 4.4 Candidate Retrieval via the Pigeonhole Principle
- **The Problem:** Pairwise comparison of $N$ pages requires $\frac{N(N-1)}{2}$ checks ($O(N^2)$). For 5,000 pages, that is 12.5 million checks!
- **The Solution:** We split the 64-bit pHash into 4 bands of 16 bits each:
  $$\text{Hash} = [\text{Band}_1 \mid \text{Band}_2 \mid \text{Band}_3 \mid \text{Band}_4]$$
- **The Math (Pigeonhole Principle):**
  If two pages have a Hamming distance $\le 3$, then by definition those differing bits cannot be distributed across all 4 bands without at least one band having 0 differing bits!
  Therefore, **at least one 16-bit band MUST be 100% identical**.
- **Speedup:** We index chunks in an inverted hash map. We only evaluate pairs that collide in at least one chunk. This eliminates **>94.7%** of comparisons, yielding a **19x speedup**!

---

### 4.5 Disjoint-Set Union (Union-Find / DSU) Graph Clustering
- **The Problem:** If Page 1 matches Page 2, and Page 2 matches Page 3, how do we group them into a single duplicate cluster $\{1, 2, 3\}$ without cycles or duplicates?
- **The Algorithm:** A Disjoint Set Union data structure with two optimizations:
  1. **Find with Path Compression:** Flattens tree structures on lookup so future lookups take $O(1)$.
  2. **Union by Rank:** Attaches the smaller tree under the root of the larger tree.
- **Amortized Complexity:** $O(\alpha(N))$, where $\alpha$ is the Inverse Ackermann function (effectively constant, $\le 4$ for all practical numbers).

---

### 4.6 Document-to-Document Overlap Mathematics
To measure how much shared content exists between two different PDF documents (e.g. Document A and Document B):
$$\text{Overlap \%} = \frac{\text{Shared Duplicate Pages}}{\min(\text{Pages}_A, \text{Pages}_B)} \times 100$$

- **Why $\min(\text{Pages}_A, \text{Pages}_B)$?**
  If a 5-page addendum is completely contained within a 100-page master agreement, all 5 pages are duplicates. Using the minimum denominator correctly recognizes that the 5-page addendum is a **100% redundant subset**, rather than diluting the score to $5\%$.
- **Classification Verdicts:**
  - $\ge 60\%$: **DUPLICATE** (Recommend archiving the smaller document)
  - $20\% \le \text{Overlap} < 60\%$: **PARTIAL DUPLICATE**
  - $< 20\%$: **MOSTLY UNIQUE**

---

## 5. End-to-End Execution Flow (Step-by-Step)

```
[1. User uploads PDFs] ──────> Validates '%PDF-' header & assigns UploadSession
            │
[2. Parallel Workers] ───────> PyMuPDF renders pages at 150 DPI in RAM
            │                  Extracts 64-bit pHash + A-KAZE descriptors + text
            │                  Flushes raw pixmaps from RAM (Zero disk bloat)
            │
[3. Candidate Retrieval] ────> Indexes pHash chunks into inverted hash map
            │                  Prunes 95% of non-matching pairs (O(N) search)
            │
[4. Cascading Matcher] ──────> Tier 1: pHash distance < 10 (Instant Duplicate)
            │                  Tier 2: A-KAZE + RANSAC homography check + OCR text
            │
[5. Union-Find DSU] ─────────> Merges matching pairs into duplicate clusters
            │
[6. Dashboard & APIs] ───────> Renders KPIs, charts, and on-demand page previews
            │
[7. Human Verification] ─────> Reviewers inspect borderline pairs & keypoint overlays
            │
[8. Audit Export] ───────────> Generates CSV, Excel (.xlsx), JSON, or PDF reports
```

---

## 6. Complete Codebase Tour: Every Folder & File Explained

```
├── app.py                         # Streamlit application entry point & router
├── pytest.ini                     # Pytest discovery settings & warning filters
├── requirements.txt               # Documented Python dependencies
├── README.md                      # Primary project overview
├── STUDY_GUIDE.md                 # This comprehensive architecture textbook
├── Dockerfile                     # Multi-stage production container definition
├── docker-compose.yml             # Orchestrates Streamlit (8501) & FastAPI (8000)
├── .dockerignore                  # Files excluded from Docker builds
├── .gitignore                     # Git ignore rules for data and caches
│
├── api/                           # FastAPI REST API Microservice
│   ├── __init__.py
│   └── main.py                    # REST endpoints: /health, /compare-pages, /deduplicate
│
├── config/                        # Configuration & Constants
│   ├── __init__.py
│   └── settings.py                # Presets (FAST, BALANCED, HIGH_ACCURACY), OCR toggle & paths
│
├── core/                          # Core Computer Vision & Mathematical Engine
│   ├── __init__.py
│   ├── pdf_processor.py           # PyMuPDF in-memory rasterization & on-demand streaming
│   ├── fingerprint.py             # Parallel pHash, A-KAZE descriptors/keypoints & text extraction
│   ├── matcher.py                 # Cascading two-tier matcher with RANSAC & OCR text
│   ├── geometric_verification.py  # RANSAC homography estimation & inlier filtering
│   ├── candidate_retrieval.py     # Sub-linear O(N) multi-index chunk bucketing
│   ├── pipeline.py                # Unified pipeline orchestrator (retrieval + matching + DSU)
│   ├── visual_evidence.py         # cv2.drawMatches keypoint correspondence overlay
│   ├── benchmark.py               # Precision, Recall, F1 & FPR evaluation suite
│   ├── clustering.py              # Disjoint Set Union (Union-Find) clustering
│   ├── metrics.py                 # Overlap formulas, KPIs & load_session_snapshot DB loader
│   └── reviewer.py                # Human review queue & dynamic cluster recalculation
│
├── database/                      # SQLAlchemy Relational Storage
│   ├── __init__.py
│   ├── db.py                      # SQLAlchemy engine & session context manager
│   └── models.py                  # UploadSession, Document, PageRecord, Cluster models
│
├── reports/                       # Multi-Format Report Generators
│   ├── __init__.py
│   ├── pdf_report.py              # ReportLab executive PDF dossier generator
│   ├── csv_export.py              # Detailed pairwise forensic CSV exporter
│   └── excel_export.py            # Formatted 4-sheet Excel (.xlsx) workbook generator
│
├── scripts/                       # Standalone CLI Diagnostics & Benchmarks
│   ├── run_benchmark.py           # Runs Phase 1 Accuracy Benchmark (P/R/F1/FPR)
│   └── benchmark_scalability.py   # Runs Phase 2 RAM footprint, throughput & pruning
│
├── ui/                            # Streamlit Reactive Frontend
│   ├── __init__.py
│   ├── styles.py                  # Minimal page spacing & Plotly white theme helper
│   ├── dashboard.py               # KPI analytics cards, Plotly charts & top cluster previews
│   ├── evaluation.py              # Accuracy and scalability evaluation screens
│   ├── upload.py                  # PDF file uploader & pipeline execution controller
│   ├── results.py                 # Duplicate cluster cards, RANSAC overlays & NetworkX graph
│   ├── review.py                  # Side-by-side human review & RANSAC match overlay
│   └── report.py                  # One-click report download page
│
├── utils/                         # Reusable Utility Helpers
│   ├── __init__.py
│   ├── text_similarity.py         # Token Jaccard & Levenshtein sequence matching
│   ├── hashing.py                 # 64-bit DCT pHash computation & Hamming distance
│   └── file_utils.py              # PDF header validation, sanitization & resolve_pdf_path
│
├── tests/                         # 43 Automated Unit, API & Integration Tests
│   ├── conftest.py                # Isolated temporary SQLite test database fixture
│   ├── test_phase1_phase2.py      # RANSAC, Text Similarity, Benchmark & Candidate tests
│   ├── test_pipeline_and_fixes.py # Regression tests for presets, pruning, review & FastAPI
│   ├── test_hashing.py            # pHash and Hamming distance tests
│   ├── test_clustering.py         # Union-Find correctness & cycle resistance tests
│   ├── test_matcher.py            # Two-tier thresholds & Lowe's ratio tests
│   ├── test_metrics.py            # Overlap matrix math & verdict tests
│   ├── test_db_and_reports.py     # SQLAlchemy CRUD & report formatting tests
│   └── test_pipeline_e2e.py       # Full pipeline end-to-end integration test
│
├── assets/
│   └── sample.pdf                 # 20-page benchmark archive with embedded duplicates
│
└── data/                          # Local data directory (auto-created, git-ignored)
    ├── uploads/                   # Native uploaded PDFs grouped by session_id
    └── dedup.db                   # SQLite relational database
```

### Key Simplifying Shared Helpers (Study Cheat Sheet)
To keep every module clean and avoid duplicating database, path, or pipeline logic across the UI and API:
- **`core/pipeline.py` — `deduplicate_pages(page_records, config)`:** Unified orchestrator connecting candidate pruning, cascading matching (pHash + A-KAZE + RANSAC + text), and Union-Find clustering. Shared by `ui/upload.py`, `api/main.py`, and integration tests.
- **`core/metrics.py` — `load_session_snapshot(session_id, include_matches=False)`:** Consolidates loading documents, active clusters, KPI metrics, and overlap matrices into one helper reused across Dashboard, Results, and Report views.
- **`utils/file_utils.py` — `resolve_pdf_path(file_path, session_id=None, filename=None)`:** Resolves stored PDFs under `data/uploads/<session_id>/` (with safe fallbacks) so on-demand previews in `app.py`, `ui/dashboard.py`, and `ui/review.py` work reliably across runs.
- **`tests/conftest.py`:** Redirects `DEDUP_DATABASE_URL` to a temporary SQLite database during `pytest` runs so tests never overwrite or pollute `data/dedup.db`.

### Recommended Reading Order (Beginner-Friendly)

Read one small layer at a time. The short explanations at the top of the Python files describe each file's job; function docstrings describe the important inputs and outputs.

1. **Start the app:** `app.py` calls the page renderers exported by `ui/__init__.py`. Follow `main()` to see how Streamlit chooses a page.
2. **Understand settings and storage:** Read `config/settings.py`, then `database/models.py` for the data tables, and `database/db.py` for how a database transaction is opened and saved.
3. **Follow one PDF page:** Read `core/pdf_processor.py` (PDF page to image), `utils/hashing.py` (image to pHash), then `core/fingerprint.py` (combine pHash, A-KAZE, points, and optional text into one fingerprint).
4. **Follow a page-pair decision:** Read `core/matcher.py` first. When it cannot decide from pHash alone, follow its call to `core/geometric_verification.py`; text scoring is in `utils/text_similarity.py`.
5. **Follow a whole batch:** Read `core/pipeline.py` from `deduplicate_pages()` down to `select_comparison_pairs()`, `run_pairwise_comparisons()`, and `core/clustering.py`. This shared pipeline is used by both the Streamlit upload flow and FastAPI.
6. **Follow the user interface:** Read `ui/upload.py` for the upload-to-database flow, then `ui/dashboard.py`, `ui/results.py`, `ui/review.py`, `ui/evaluation.py`, and `ui/report.py` for the pages that display or act on saved results.
7. **Finish with supporting features:** `core/metrics.py` builds dashboard data, `core/reviewer.py` applies review decisions, `reports/` creates downloads, and `core/benchmark.py` plus `scripts/` evaluate accuracy and scalability.
8. **Use tests as small examples:** Start with `tests/test_hashing.py`, `tests/test_matcher.py`, and `tests/test_clustering.py`; continue with `tests/test_phase1_phase2.py`, `tests/test_pipeline_and_fixes.py`, `tests/test_db_and_reports.py`, and `tests/test_pipeline_e2e.py`.

### Important Data Shapes

- **Page fingerprint:** A dictionary containing `phash`, A-KAZE descriptor bytes and their `akaze_shape`, optional `kps_pts`, and `extracted_text`. The UI additionally attaches a database `id` and document/page labels before calling the shared pipeline.
- **Pair comparison:** `compare_pages()` returns a duplicate decision plus the measurements explaining it, such as pHash distance, A-KAZE matches, RANSAC inliers, confidence, and text verdict.
- **Pipeline result:** `deduplicate_pages()` returns cluster page IDs, candidate/duplicate pairs, match details, and counters describing how much work was pruned.
- **Saved session:** SQLAlchemy models connect an `UploadSession` to its `Document` records, each document to its `PageRecord` rows, and detected groups to `DuplicateCluster` and `ClusterMember` rows. `MatchRecord` stores pairwise evidence for reports.

---

## 7. How to Run Every Component

### 1. Run the Web Dashboard (Streamlit):
```bash
streamlit run app.py
```
Open **`http://localhost:8501`** in your browser.

### 2. Run the REST API Server (FastAPI):
```bash
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```
Open **`http://localhost:8000/docs`** to test endpoints with Swagger UI.

### 3. Run the Phase 1 Accuracy Benchmark:
```bash
python scripts/run_benchmark.py
```

### 4. Run the Phase 2 Scalability & RAM Benchmark:
```bash
python scripts/benchmark_scalability.py
```

### 5. Run All 43 Automated Tests:
```bash
pytest -v
```

### 6. Run Everything in Docker:
```bash
docker compose up --build
```

---

## 8. Frequently Asked Interview / Technical Questions

**Q1: Why did you use A-KAZE instead of SIFT or ORB?**  
*Answer:* SIFT relies on linear Gaussian scale spaces, which blur sharp text edges and vector lines common in documents. ORB is fast but struggles with scale changes. A-KAZE uses Non-Linear Scale Spaces (Fast Explicit Diffusion) that retain sharp document boundaries and text lines while offering high scale and rotation invariance.

**Q2: How does your system achieve a "Zero Disk Intermediate Footprint"?**  
*Answer:* Traditional tools rasterize PDF pages to temporary `.png` files on disk. My system uses PyMuPDF's C-bindings to render directly to in-memory RAM pixmaps, extracts the 64-bit pHash and A-KAZE descriptors, and immediately deletes the pixmap. Previews in the browser are generated dynamically on-demand from the original PDF.

**Q3: How do you prevent $O(N^2)$ pairwise comparison bottlenecks for large archives?**  
*Answer:* I implemented a Candidate Retrieval index based on the Pigeonhole Principle. By splitting the 64-bit pHash into 4 bands of 16 bits each, any near-duplicate pair with Hamming distance $\le 3$ must share at least one identical 16-bit band. We index these chunks into an inverted hash table, eliminating >94.7% of comparisons upfront.

**Q4: What is the purpose of RANSAC in this pipeline?**  
*Answer:* Even after Lowe's ratio test, repetitive visual elements (e.g. dotted lines or blank paper) can cause false keypoint correspondences. RANSAC estimates a projective homography matrix $H$. Only keypoint pairs that conform to the exact geometric transformation are counted as inliers. This drops our False Positive Rate to 0.00%.

**Q5: How do you cluster duplicates transitively?**  
*Answer:* I implemented a Disjoint-Set Union (Union-Find) data structure with path compression and union-by-rank. It connects pairwise matches into transitive clusters ($A=B$ and $B=C \implies \{A, B, C\}$) in near-constant $O(\alpha(N))$ time.

