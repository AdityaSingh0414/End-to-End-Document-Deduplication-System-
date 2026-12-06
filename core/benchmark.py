"""
core/benchmark.py
-----------------
Benchmark dataset generator and evaluation suite for visual document deduplication.

Metrics Computed:
-----------------
1. Precision = TP / (TP + FP)
   How many detected duplicates were genuine duplicates?
2. Recall = TP / (TP + FN)
   How many actual duplicates in the corpus did the system successfully catch?
3. F1-Score = 2 * (Precision * Recall) / (Precision + Recall)
   Harmonic mean of precision and recall.
4. False Positive Rate (FPR) = FP / (FP + TN)
   The rate at which unique, distinct pages were wrongly flagged as duplicates.
5. Overall Accuracy = (TP + TN) / Total
"""

import os
from typing import List, Dict, Any
from core.pdf_processor import get_page_count
from core.fingerprint import create_page_fingerprint
from core.matcher import compare_pages
from config.settings import DedupConfig, DEFAULT_CONFIG


def generate_sample_benchmark_pairs(pdf_path: str) -> List[Dict[str, Any]]:
    """
    Builds a labeled ground-truth benchmark suite from a sample PDF archive.
    In assets/sample.pdf (20 pages), pages 11..20 are known duplicates of pages 1..10.
    """
    total_pages = get_page_count(pdf_path)
    pairs = []

    if total_pages >= 20:
        # 1. Known Duplicate Pairs (Pages 1..10 match 11..20)
        for i in range(1, 11):
            pairs.append({
                "page_a": i,
                "page_b": i + 10,
                "ground_truth": True,
                "category": "KNOWN_DUPLICATE",
            })

        # 2. Known Unique / Non-Duplicate Pairs
        for i in range(1, 10):
            pairs.append({
                "page_a": i,
                "page_b": i + 1,
                "ground_truth": False,
                "category": "KNOWN_UNIQUE",
            })
        pairs.append({
            "page_a": 1,
            "page_b": 5,
            "ground_truth": False,
            "category": "KNOWN_UNIQUE",
        })
        pairs.append({
            "page_a": 3,
            "page_b": 8,
            "ground_truth": False,
            "category": "KNOWN_UNIQUE",
        })
    else:
        # Fallback for arbitrary smaller PDFs
        for i in range(1, total_pages + 1):
            for j in range(i + 1, total_pages + 1):
                pairs.append({
                    "page_a": i,
                    "page_b": j,
                    "ground_truth": False,
                    "category": "ASSUMED_UNIQUE",
                })

    return pairs


def compute_evaluation_metrics(
    y_true: List[bool],
    y_pred: List[bool],
) -> Dict[str, Any]:
    """
    Computes precision, recall, F1, accuracy, and false positive rate.
    """
    tp = sum(1 for yt, yp in zip(y_true, y_pred) if yt and yp)
    fp = sum(1 for yt, yp in zip(y_true, y_pred) if (not yt) and yp)
    tn = sum(1 for yt, yp in zip(y_true, y_pred) if (not yt) and (not yp))
    fn = sum(1 for yt, yp in zip(y_true, y_pred) if yt and (not yp))

    total = len(y_true)
    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 1.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 1.0
    f1 = round(2 * (precision * recall) / (precision + recall), 4) if (precision + recall) > 0 else 0.0
    fpr = round(fp / (fp + tn), 4) if (fp + tn) > 0 else 0.0
    accuracy = round((tp + tn) / total, 4) if total > 0 else 0.0

    return {
        "total_evaluations": total,
        "true_positives": tp,
        "false_positives": fp,
        "true_negatives": tn,
        "false_negatives": fn,
        "precision": precision,
        "recall": recall,
        "f1_score": f1,
        "false_positive_rate": fpr,
        "accuracy": accuracy,
    }


def run_benchmark_on_pdf(
    pdf_path: str,
    config: DedupConfig = DEFAULT_CONFIG,
) -> Dict[str, Any]:
    """
    Fingerprints pages, evaluates pairwise predictions against labeled ground truth,
    and returns comprehensive metrics.
    """
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF not found at {pdf_path}")

    labeled_pairs = generate_sample_benchmark_pairs(pdf_path)

    # Collect unique page indices required
    needed_pages = sorted(list({p["page_a"] for p in labeled_pairs} | {p["page_b"] for p in labeled_pairs}))

    # Extract fingerprints in RAM
    fingerprints = {}
    for p_num in needed_pages:
        fingerprints[p_num] = create_page_fingerprint(
            pdf_path=pdf_path,
            page_number=p_num,
            dpi=config.render_dpi,
            akaze_size=config.akaze_image_size,
            max_descriptors=config.max_akaze_descriptors,
            extract_text=config.enable_ocr,
        )

    y_true = []
    y_pred = []
    details = []

    for item in labeled_pairs:
        pa, pb = item["page_a"], item["page_b"]
        gt = item["ground_truth"]

        data_a = fingerprints[pa]
        data_b = fingerprints[pb]

        match_res = compare_pages(data_a, data_b, config=config)
        is_dup = match_res["is_duplicate"]

        y_true.append(gt)
        y_pred.append(is_dup)

        status = "CORRECT" if (gt == is_dup) else "ERROR"
        details.append({
            "page_a": pa,
            "page_b": pb,
            "ground_truth": gt,
            "predicted": is_dup,
            "status": status,
            "phash_distance": match_res["phash_distance"],
            "akaze_matches": match_res["akaze_matches"],
            "similarity_score": match_res["similarity_score"],
            "match_stage": match_res["match_stage"],
        })

    metrics = compute_evaluation_metrics(y_true, y_pred)
    return {
        "metrics": metrics,
        "details": details,
        "config_mode": config.mode,
    }
