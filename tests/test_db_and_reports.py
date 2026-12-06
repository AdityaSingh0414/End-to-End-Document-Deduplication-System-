"""Check database relationships and the byte formats produced by each report exporter."""

from database.db import init_db, get_db
from database.models import UploadSession, Document, PageRecord
from reports.csv_export import generate_csv_bytes
from reports.excel_export import generate_excel_bytes
from reports.pdf_report import generate_pdf_report_bytes


def test_database_crud():
    init_db()
    with get_db() as db:
        # Create session
        session = UploadSession(status="COMPLETED", total_documents=1, total_pages=5)
        db.add(session)
        db.flush()
        s_id = session.id

        # Create document
        doc = Document(session_id=s_id, filename="test.pdf", file_path="/tmp/test.pdf", total_pages=5)
        db.add(doc)
        db.flush()

        # Create page
        page = PageRecord(document_id=doc.id, page_number=1, phash="1234567890abcdef")
        db.add(page)
        db.flush()

        # Query back
        fetched = db.query(UploadSession).filter(UploadSession.id == s_id).first()
        assert fetched is not None
        assert fetched.total_pages == 5
        assert len(fetched.documents) == 1
        assert fetched.documents[0].pages[0].phash == "1234567890abcdef"


def test_reports_generation():
    metrics = {
        "total_documents": 2,
        "total_pages": 20,
        "unique_pages": 16,
        "duplicate_pages": 4,
        "duplicate_clusters": 2,
        "redundancy_pct": 20.0,
        "cross_pdf_duplicates": 4,
        "intra_pdf_duplicates": 0,
        "processing_time": 1.5,
        "pages_per_sec": 13.3,
        "total_comparisons": 190,
        "akaze_comparisons": 10,
        "phash_filter_pct": 94.7,
    }

    pair_details = [
        {
            "doc_a": "DocA.pdf",
            "doc_b": "DocB.pdf",
            "shared_pages": 4,
            "pages_a": 10,
            "pages_b": 10,
            "overlap_pct": 40.0,
            "verdict": "PARTIAL DUPLICATE",
        }
    ]

    clusters_data = [
        {
            "cluster_index": 1,
            "members": [
                {
                    "pdf_filename": "DocA.pdf",
                    "page_number": 1,
                    "match_stage": "pHash",
                    "similarity_score": 98.0,
                    "confidence": "VERY HIGH",
                    "active": True,
                    "review_status": "PENDING",
                },
                {
                    "pdf_filename": "DocB.pdf",
                    "page_number": 2,
                    "match_stage": "pHash",
                    "similarity_score": 98.0,
                    "confidence": "VERY HIGH",
                    "active": True,
                    "review_status": "PENDING",
                },
            ],
        }
    ]

    matches_data = [
        {
            "document_a": "DocA.pdf",
            "page_a": 1,
            "document_b": "DocB.pdf",
            "page_b": 2,
            "phash_distance": 2,
            "akaze_matches": 0,
            "similarity_score": 98.0,
            "confidence": "VERY HIGH",
            "match_stage": "pHash",
            "review_status": "CONFIRMED",
        }
    ]

    matrix_rows = [{"Document": "DocA.pdf", "DocA.pdf": 100.0, "DocB.pdf": 40.0}]

    # CSV
    csv_bytes = generate_csv_bytes(matches_data)
    assert len(csv_bytes) > 0
    assert b"DocA.pdf" in csv_bytes

    # Excel
    excel_bytes = generate_excel_bytes(metrics, matches_data, clusters_data, matrix_rows)
    assert len(excel_bytes) > 0
    assert excel_bytes.startswith(b"PK")  # ZIP header of xlsx

    # PDF
    pdf_bytes = generate_pdf_report_bytes(999, metrics, pair_details, clusters_data)
    assert len(pdf_bytes) > 0
    assert pdf_bytes.startswith(b"%PDF-")

    # PDF with XML-special characters in filenames (&, <, >) must not crash ReportLab
    special_pairs = [
        {"doc_a": "R&D_<2026>.pdf", "doc_b": "Legal&Ops.pdf", "shared_pages": 1, "overlap_pct": 50.0, "verdict": "PARTIAL DUPLICATE"}
    ]
    special_clusters = [
        {
            "cluster_index": 1,
            "members": [
                {"pdf_filename": "R&D_<2026>.pdf", "page_number": 1, "match_stage": "pHash", "similarity_score": 100.0}
            ],
        }
    ]
    special_pdf = generate_pdf_report_bytes(1000, metrics, special_pairs, special_clusters)
    assert special_pdf.startswith(b"%PDF-")
