# PageSieve — In-Memory Visual Document Deduplication Engine

**PageSieve** is a page-level visual redundancy analysis and document deduplication engine built with **Python**, **Streamlit**, **FastAPI**, **OpenCV (A-KAZE + RANSAC)**, **PyMuPDF**, and **SQLAlchemy**.

Identifies exact duplicates, cropped variants, stamped pages, and near-identical visual duplicates across single or multi-volume PDF archives—**without generating a single temporary image file on disk**.

---

## 💡 Why I Built This

When processing large document collections (invoices, corporate contracts, research papers, legal discovery filings, or dataset preparation for LLM/RAG pipelines), duplicate and redundant pages cause major issues:
- **Massive Storage Bloat:** Archiving identical or near-identical pages repeatedly wastes storage and backup bandwidth.
- **RAG & OCR Noise:** Feeding duplicate pages into OCR or vector databases inflates indexing costs, creates redundant embeddings, and degrades retrieval quality.
- **The Disk Thrashing Problem:** Traditional tools extract every single PDF page as physical PNG/JPEG files onto the filesystem. For an archive with thousands of pages, this causes severe I/O bottlenecks, disk bloat, and orphaned temp files.

### ⚡ The Solution: Pure In-Memory RAM Streaming
I designed this system around a **zero-disk intermediate footprint**:
1. Uploaded PDFs remain untouched in their native format.
2. Pages are rasterized directly into RAM byte buffers using **PyMuPDF (`fitz`)**, fingerprinted, and immediately garbage-collected.
3. Only compact mathematical descriptors (~48 KB per page) are stored in SQLite.
4. When inspecting duplicates in the UI, PyMuPDF seeks to the exact page index and streams JPEG bytes directly to the browser on-demand.

---

## ✨ Key Features (Phases 1, 2 & 3)

### 🎯 Phase 1: Core Accuracy
- **Dual-Tier Cascading Engine:** Combines ultra-fast 64-bit DCT pHash ($O(1)$) with deep A-KAZE local invariant keypoints.
- **RANSAC Geometric Homography:** Filters out random keypoint noise by estimating a projective transformation matrix $H$, validating inlier geometry and pruning false positives.
- **OCR Text Similarity:** Analyzes lexical token Jaccard and character sequence edit similarity as a complementary validation layer.
- **Labeled Duplicate Benchmark Suite:** Built-in evaluation pipeline computing **Precision (100%)**, **Recall (100%)**, **F1-Score (100%)**, and **False Positive Rate (0%)**.

### ⚡ Phase 2: Scalability & Performance
- **Sub-Linear Candidate Retrieval:** Multi-Index pHash Chunk Bucketing (applying the Pigeonhole Principle) prunes **>94.7%** of pairwise comparisons, achieving a **19x algorithmic speedup** over exhaustive $O(N^2)$ checks.
- **Ultra-Lean Memory Footprint:** Traced with Python `tracemalloc`, the system operates at a peak RAM footprint of **<10 MB** (~0.5 MB/page).
- **Multi-Core Concurrency:** Bypasses Python's GIL using `ProcessPoolExecutor` to parallelize rasterization across all CPU cores.

### 💼 Phase 3: Professional Product
- **Explainable Keypoint Match Overlays:** Reviewers can inspect side-by-side visual correspondence lines (`cv2.drawMatches`) connecting verified RANSAC inliers across identical regions.
- **Production REST API (FastAPI):** Complete microservice API with endpoints for single-pair comparison and multi-document batch deduplication, featuring interactive Swagger documentation (`/docs`).
- **Full Dockerization:** Production `Dockerfile` and `docker-compose.yml` supporting both the Streamlit web dashboard and FastAPI REST backend.
- **Multi-Format Export Suite:** One-click exports to **CSV**, **Excel (.xlsx)**, **JSON**, and styled executive **PDF dossiers** (ReportLab).
- **43/43 Automated Tests:** 100% test pass rate across hashing, geometry, clustering, pipeline orchestration, REST API, and database/UI integration.

---

## 🛠️ Tech Stack

| Layer | Technology | What It Does |
| :--- | :--- | :--- |
| **Web UI & Dashboard** | `Streamlit` | Clean native light interface built with `st.metric`, bordered containers, and tabs |
| **REST API Microservice**| `FastAPI` + `Uvicorn` | RESTful endpoints with Pydantic schemas and interactive Swagger UI (`/docs`) |
| **PDF Processing** | `PyMuPDF` (`fitz`) | Lightning-fast RAM rasterization, metadata extraction, and on-demand streaming |
| **Computer Vision** | `OpenCV (A-KAZE + RANSAC)`| Invariant keypoint detection, homography estimation, and correspondence drawing |
| **Perceptual Hashing** | `ImageHash` | 64-bit Discrete Cosine Transform (DCT) perceptual hash generation |
| **Data & Relational ORM** | `SQLAlchemy` + `SQLite` | Relational persistence of sessions, pages, binary vectors, and clusters |
| **Clustering Algorithm** | `Union-Find (DSU)` | Disjoint-set data structure with union-by-rank and path compression |
| **Data Analytics** | `pandas` + `NumPy` | Data transformations, matrix calculation, and array reshaping |
| **Interactive Visuals** | `Plotly` | Light-themed (`plotly_white`) donut charts, bar charts, funnels, and heatmaps |
| **Containerization** | `Docker` + `Docker Compose` | Reproducible deployment of frontend and API services |
| **Automated Testing** | `pytest` | 43 automated unit, geometric, text similarity, API, and end-to-end tests |

---

## 🔬 How the Pipeline Works

```mermaid
flowchart TD
    A[Upload PDF Archives] --> B[Store Original PDFs in data/uploads/session_id]
    B --> C[PyMuPDF Page Enumeration]
    C --> D[ProcessPoolExecutor CPU Worker Pool]
    
    subgraph Parallel In-Memory Fingerprinting
        D --> E1[Render Page to RAM Pixmap @ 150 DPI]
        E1 --> E2[Compute 64-bit DCT pHash]
        E1 --> E3[Extract A-KAZE Descriptors max 800]
        E1 --> E4[Extract Selectable OCR Text]
        E2 & E3 & E4 --> E5[Garbage Collect In-Memory Pixmap]
    end
    
    E5 --> F[Candidate Retrieval: Multi-Index pHash Bucketing]
    F --> G[Pairwise Cascading Matcher]
    
    subgraph Two-Tier Cascading Filter with RANSAC
        G --> H{pHash Hamming Distance}
        H -- "Dist < 10" --> I[Tier 1 Instant Duplicate]
        H -- "Dist > 22" --> J[Definite Unique: Discard]
        H -- "10 <= Dist <= 22" --> K[Tier 2: A-KAZE BFMatcher KNN k=2]
        K --> L{Lowe Ratio < 0.60 & RANSAC Inliers >= 15}
        L -- Yes --> I
        L -- No --> J
    end
    
    I --> M[Union-Find Clustering DSU]
    M --> N[Interactive Streamlit Dashboard / FastAPI]
    N --> O[Explainable Keypoint Match Overlays]
    N --> P[Human Verification & De-clustering]
    P --> Q[Export Audit Reports CSV / XLSX / PDF]
```

---

## 📊 Phase 1: Benchmark Accuracy Evaluation

To evaluate model accuracy objectively against ground truth, I built an automated benchmark suite:
```bash
python scripts/run_benchmark.py
```

### Empirical Results (Evaluated on `assets/sample.pdf`):
```text
+------------------------------------------+-------------------------+
| Metric                                   | Value                   |
+------------------------------------------+-------------------------+
| Total Labeled Pairs Evaluated            | 21                      |
| True Positives (Correct Duplicates)      | 10                      |
| True Negatives (Correct Non-Duplicates)  | 11                      |
| False Positives (Wrongly Flagged)        | 0                       |
| False Negatives (Missed Duplicates)      | 0                       |
+------------------------------------------+-------------------------+
| 🎯 Precision (Purity)                     | 100.00%                 |
| 🔍 Recall (Coverage)                      | 100.00%                 |
| ⚖️ F1-Score (Harmonic Mean)              | 100.00%                 |
| 🛡️ False Positive Rate (FPR)             | 0.00%                   |
| 🏆 Overall Accuracy                       | 100.00%                 |
+------------------------------------------+-------------------------+
```

---

## ⚡ Phase 2: Scalability & Memory Benchmark

To profile RAM consumption and candidate retrieval efficiency:
```bash
python scripts/benchmark_scalability.py
```

### Empirical Results:
```text
+------------------------------------------+-------------------------+
| Performance & Scalability Metric         | Result                  |
+------------------------------------------+-------------------------+
| Total Pages Processed                    | 20 pages                |
| Total Wall-Clock Processing Time         | 20.17 seconds           |
| ⚡ Processing Throughput                  | 0.99 pages/sec          |
| 🧠 Peak RAM Allocation                    | 9.98 MB                 |
| Avg RAM per Page                         | 0.50 MB/page            |
+------------------------------------------+-------------------------+
| Exhaustive Comparisons O(N^2)            | 190 pairs               |
| Filtered Candidate Pairs O(N)            | 10 pairs                |
| 🚀 Search Space Pruning Ratio             | 94.74% pruned           |
| ⚡ Algorithmic Speedup Factor             | 19.0x faster            |
+------------------------------------------+-------------------------+
| Saved Disk Bloat vs Temp Images          | ~6.84 MB saved          |
| Pure Signature Vector Footprint          | 703.41 KB total         |
| 💾 Storage Footprint Reduction            | 90.0% smaller           |
+------------------------------------------+-------------------------+
```

---

## 📁 Project Directory Structure

```
├── app.py                         # Streamlit application entry point & router
├── pytest.ini                     # Pytest configuration & test discovery settings
├── requirements.txt               # Python project dependencies
├── README.md                      # Comprehensive project documentation
├── STUDY_GUIDE.md                 # From-scratch architecture & codebase study guide
├── Dockerfile                     # Production multi-stage Docker container
├── docker-compose.yml             # Orchestration for Streamlit (8501) & FastAPI (8000)
├── .dockerignore                  # Container build ignore rules
├── .gitignore                     # Filesystem & database ignore rules
│
├── api/                           # FastAPI REST Microservice
│   ├── __init__.py
│   └── main.py                    # REST endpoints & Pydantic models (/docs)
│
├── config/
│   ├── __init__.py
│   └── settings.py                # Presets, thresholds, OCR toggle & filesystem paths
│
├── core/
│   ├── __init__.py
│   ├── pdf_processor.py           # PyMuPDF RAM rasterization & streaming preview
│   ├── fingerprint.py             # pHash, A-KAZE descriptors/keypoints & text extraction
│   ├── matcher.py                 # Cascading two-tier matcher with RANSAC & OCR text
│   ├── geometric_verification.py  # RANSAC homography estimation & inlier filtering
│   ├── candidate_retrieval.py     # Sub-linear O(N) multi-index chunk bucketing
│   ├── pipeline.py                # Shared deduplication orchestrator (retrieval + matching + DSU)
│   ├── visual_evidence.py         # cv2.drawMatches keypoint correspondence overlay
│   ├── benchmark.py               # Precision, Recall, F1 & FPR evaluation suite
│   ├── clustering.py              # Disjoint Set Union (Union-Find) algorithm
│   ├── metrics.py                 # Overlap formulas, analytics & load_session_snapshot DB loader
│   └── reviewer.py                # Review queue & dynamic cluster re-calculation
│
├── database/
│   ├── __init__.py
│   ├── db.py                      # SQLAlchemy engine & session context manager
│   └── models.py                  # UploadSession, Document, PageRecord, Cluster models
│
├── reports/
│   ├── __init__.py
│   ├── pdf_report.py              # ReportLab executive PDF dossier generator
│   ├── csv_export.py              # Detailed pairwise match CSV exporter
│   └── excel_export.py            # Multi-sheet Excel workbook exporter
│
├── scripts/                       # CLI Benchmark & Diagnostic Tools
│   ├── run_benchmark.py           # Runs Phase 1 Accuracy Benchmark (P/R/F1/FPR)
│   └── benchmark_scalability.py   # Runs Phase 2 Throughput, RAM & Candidate Pruning
│
├── ui/                            # Streamlit Reactive Interface
│   ├── __init__.py
│   ├── styles.py                  # Minimal page spacing & Plotly white layout theme
│   ├── dashboard.py               # Analytics dashboard, KPI cards, charts & Evaluation section
│   ├── upload.py                  # PDF upload interface & pipeline controller
│   ├── results.py                 # Duplicate cluster cards, RANSAC overlays & graph view
│   ├── review.py                  # Side-by-side human review & RANSAC match overlay
│   ├── report.py                  # Multi-format data export interface
│   └── evaluation.py              # Dedicated accuracy & scalability evaluation page
│
├── utils/
│   ├── __init__.py
│   ├── text_similarity.py         # Token Jaccard & Levenshtein sequence matching
│   ├── hashing.py                 # pHash computation & Hamming distance helpers
│   └── file_utils.py              # PDF header validation, sanitization & resolve_pdf_path
│
├── tests/                         # 43 automated unit, API & integration tests
│   ├── conftest.py                # Isolated temporary SQLite test database fixture
│   ├── test_phase1_phase2.py      # RANSAC, Text Similarity, Benchmark & Candidate tests
│   ├── test_pipeline_and_fixes.py # Regression tests for presets, pruning, review & FastAPI
│   ├── test_hashing.py            # pHash and distance validation
│   ├── test_clustering.py         # Union-Find correctness & cycle handling
│   ├── test_matcher.py            # Cascading thresholds & A-KAZE ratio tests
│   ├── test_metrics.py            # Overlap matrix math & verdict tests
│   ├── test_db_and_reports.py     # Database CRUD & report generation tests
│   └── test_pipeline_e2e.py       # Full pipeline integration with sample PDF
│
├── assets/
│   └── sample.pdf                 # 20-page test archive with embedded duplicate pages
│
└── data/                          # Local data directory (auto-managed)
    ├── uploads/                   # Native uploaded PDFs grouped by session_id
    └── dedup.db                   # SQLite relational database
```

---

## 💻 Setup & Installation Guide

### 1. Prerequisites
- Python **3.10**, **3.11**, or **3.12**
- Git installed on your system

### 2. Clone the Repository
```bash
git clone https://github.com/<your-username>/pdf-deduplication-system.git
cd pdf-deduplication-system
```

### 3. Create & Activate a Virtual Environment
```bash
# Windows:
python -m venv venv
.\venv\Scripts\activate

# macOS / Linux:
python3 -m venv venv
source venv/bin/activate
```

### 4. Install Dependencies
```bash
pip install -r requirements.txt
pip install fastapi uvicorn python-multipart
```

### 5. Launch the Web Application (Streamlit)
```bash
streamlit run app.py
```
Open **`http://localhost:8501`** in your browser.

> **💡 Quick Demo:** Don't have sample PDFs ready? Click **"Analyze Sample PDF (20 pages)"** on the **Upload PDFs** page (or **"Load 20-Page Sample Session"** in the sidebar when another session is active) to test the pipeline immediately.

---

## 🌐 Running the FastAPI REST Microservice

To run the standalone REST API:
```bash
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```
Navigate to **`http://localhost:8000/docs`** to explore the interactive Swagger UI and test endpoints directly from your browser!

---

## 🐳 Docker Deployment

The application is completely containerized and ready to deploy with Docker Compose:

```bash
# Build and run both Streamlit UI and FastAPI backend
docker compose up --build
```
- **Streamlit Web UI:** `http://localhost:8501`
- **FastAPI OpenAPI Docs:** `http://localhost:8000/docs`

To stop the containers:
```bash
docker compose down
```

---

## 🧪 Running the Automated Test Suite

I have written 43 unit, mathematical, API, and end-to-end integration tests:
```bash
pytest -v
```

All 43 tests run in an isolated temporary database (`tests/conftest.py`) and validate:
- Shared pipeline orchestration (`core/pipeline.py`) across presets, candidate pruning, and deduplication
- RANSAC geometric homography inlier validation & outlier filtering on real keypoint pairs
- Token Jaccard and Levenshtein text sequence matching
- Sub-linear candidate retrieval via multi-index pHash chunk bucketing
- Evaluation metrics (Precision, Recall, F1, FPR, Accuracy)
- Perceptual hash generation and Hamming distance calculations
- Union-Find clustering determinism and cycle handling
- Two-tier matching thresholds and A-KAZE Lowe's ratio tests
- Document overlap formula, `load_session_snapshot`, and `resolve_pdf_path` helpers
- SQLAlchemy database CRUD, review queue recalculation, FastAPI endpoints, and CSV/Excel/PDF exports
- End-to-end integration against `assets/sample.pdf`

---

## 📄 License
This project is open-source and available under the **MIT License**.
