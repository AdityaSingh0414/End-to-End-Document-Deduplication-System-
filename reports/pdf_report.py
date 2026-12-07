"""Build a printable PDF summary of session metrics, overlaps, and duplicate clusters."""

import io
from xml.sax.saxutils import escape
from typing import Dict, List, Any
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle


def generate_pdf_report_bytes(
    session_id: int,
    metrics: Dict[str, Any],
    pair_details: List[Dict[str, Any]],
    clusters_data: List[Dict[str, Any]],
) -> bytes:
    """Generates a professional PDF report summarizing deduplication results."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=40,
        leftMargin=40,
        topMargin=40,
        bottomMargin=40,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=20,
        leading=24,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=6,
    )
    subtitle_style = ParagraphStyle(
        "ReportSubtitle",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#475569"),
        spaceAfter=15,
    )
    section_style = ParagraphStyle(
        "SectionHeader",
        parent=styles["Heading2"],
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#1e293b"),
        spaceBefore=12,
        spaceAfter=8,
    )
    body_style = ParagraphStyle(
        "BodyDark",
        parent=styles["Normal"],
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#334155"),
    )
    table_text_style = ParagraphStyle(
        "TableText",
        parent=styles["Normal"],
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#1e293b"),
    )
    table_head_style = ParagraphStyle(
        "TableHead",
        parent=styles["Normal"],
        fontSize=8,
        leading=10,
        fontName="Helvetica-Bold",
        textColor=colors.white,
    )

    story = []

    # Title & Subtitle
    story.append(Paragraph("PageSieve — Visual Document Redundancy Audit Report", title_style))
    story.append(
        Paragraph(
            f"Session #{session_id} • Engine: PyMuPDF + pHash (DCT) + OpenCV A-KAZE • Zero Disk Intermediate Footprint",
            subtitle_style,
        )
    )
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#0f766e"), spaceAfter=15))

    # 1. Executive Summary Table
    story.append(Paragraph("1. Executive Summary", section_style))
    summary_data = [
        [Paragraph("Metric", table_head_style), Paragraph("Value", table_head_style),
         Paragraph("Metric", table_head_style), Paragraph("Value", table_head_style)],
        [Paragraph("Total Documents", table_text_style), Paragraph(str(metrics.get("total_documents", 0)), table_text_style),
         Paragraph("Total Pages", table_text_style), Paragraph(str(metrics.get("total_pages", 0)), table_text_style)],
        [Paragraph("Unique Pages", table_text_style), Paragraph(str(metrics.get("unique_pages", 0)), table_text_style),
         Paragraph("Duplicate Pages", table_text_style), Paragraph(str(metrics.get("duplicate_pages", 0)), table_text_style)],
        [Paragraph("Duplicate Clusters", table_text_style), Paragraph(str(metrics.get("duplicate_clusters", 0)), table_text_style),
         Paragraph("Overall Redundancy %", table_text_style), Paragraph(f"<b>{metrics.get('redundancy_pct', 0.0)}%</b>", table_text_style)],
        [Paragraph("Cross-PDF Duplicates", table_text_style), Paragraph(str(metrics.get("cross_pdf_duplicates", 0)), table_text_style),
         Paragraph("Intra-PDF Duplicates", table_text_style), Paragraph(str(metrics.get("intra_pdf_duplicates", 0)), table_text_style)],
        [Paragraph("Processing Time", table_text_style), Paragraph(f"{metrics.get('processing_time', 0.0)} sec", table_text_style),
         Paragraph("Throughput", table_text_style), Paragraph(f"{metrics.get('pages_per_sec', 0.0)} pages/sec", table_text_style)],
    ]
    t_summary = Table(summary_data, colWidths=[130, 135, 130, 135])
    t_summary.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f8fafc"), colors.white]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(t_summary)
    story.append(Spacer(1, 15))

    # 2. Document Pair Analysis (Overlap Matrix & Verdicts)
    story.append(Paragraph("2. Document Pair Overlap & Redundancy Verdicts", section_style))
    if pair_details:
        pair_table_data = [
            [Paragraph("Document A", table_head_style), Paragraph("Document B", table_head_style),
             Paragraph("Shared", table_head_style), Paragraph("Overlap %", table_head_style),
             Paragraph("Verdict", table_head_style)]
        ]
        for p in pair_details:
            pair_table_data.append([
                Paragraph(escape(p["doc_a"][:28]), table_text_style),
                Paragraph(escape(p["doc_b"][:28]), table_text_style),
                Paragraph(str(p["shared_pages"]), table_text_style),
                Paragraph(f"{p['overlap_pct']}%", table_text_style),
                Paragraph(f"<b>{escape(str(p['verdict']))}</b>", table_text_style),
            ])
        t_pair = Table(pair_table_data, colWidths=[145, 145, 60, 75, 105])
        t_pair.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f8fafc"), colors.white]),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(t_pair)
    else:
        story.append(Paragraph("No cross-document duplicate pairs detected.", body_style))

    story.append(Spacer(1, 15))

    # 3. Duplicate Clusters Summary (top clusters)
    story.append(Paragraph("3. Duplicate Clusters Breakdown", section_style))
    if clusters_data:
        cluster_table_data = [
            [Paragraph("Cluster", table_head_style), Paragraph("Size", table_head_style),
             Paragraph("Documents & Pages", table_head_style), Paragraph("Stage", table_head_style),
             Paragraph("Similarity", table_head_style)]
        ]
        for cl in clusters_data[:20]:  # Top 20 clusters for concise PDF
            c_idx = cl.get("cluster_index", 0)
            m_list = cl.get("members", [])
            doc_pages = ", ".join([f"{m['pdf_filename']} p.{m['page_number']}" for m in m_list[:4]])
            if len(m_list) > 4:
                doc_pages += f" (+{len(m_list)-4} more)"
            first_m = m_list[0] if m_list else {}
            stage = first_m.get("match_stage", "pHash")
            sim = f"{first_m.get('similarity_score', 0.0)}%"

            cluster_table_data.append([
                Paragraph(f"#{c_idx}", table_text_style),
                Paragraph(str(len(m_list)), table_text_style),
                Paragraph(escape(doc_pages), table_text_style),
                Paragraph(escape(str(stage)), table_text_style),
                Paragraph(sim, table_text_style),
            ])
        t_clusters = Table(cluster_table_data, colWidths=[55, 45, 270, 75, 85])
        t_clusters.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f8fafc"), colors.white]),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(t_clusters)
    else:
        story.append(Paragraph("No duplicate clusters found in this session.", body_style))

    story.append(Spacer(1, 15))

    # 4. Algorithmic Performance & Two-Tier Filtering
    story.append(Paragraph("4. Engine Performance & Two-Tier Filter Efficacy", section_style))
    perf_text = (
        f"The two-stage cascading filter performed <b>{metrics.get('total_comparisons', 0):,}</b> total page evaluations. "
        f"pHash fast filtering successfully bypassed A-KAZE local feature matching for <b>{metrics.get('phash_filter_pct', 100.0)}%</b> "
        f"of pairs, requiring deep A-KAZE feature analysis on only <b>{metrics.get('akaze_comparisons', 0):,}</b> ambiguous pairs. "
        f"Overall throughput reached <b>{metrics.get('pages_per_sec', 0.0)} pages/second</b>."
    )
    story.append(Paragraph(perf_text, body_style))

    doc.build(story)
    return buffer.getvalue()
