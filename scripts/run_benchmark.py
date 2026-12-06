"""
scripts/run_benchmark.py
------------------------
CLI runner for Phase 1 Core Accuracy Evaluation.
Computes Precision, Recall, F1, and False Positive Rate on labeled benchmark pairs.

Usage:
------
    python scripts/run_benchmark.py
"""

import os
import sys
import json

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.benchmark import run_benchmark_on_pdf
from config.settings import DedupConfig


def main():
    print("=" * 70)
    print("📊 Phase 1: Labeled Benchmark Accuracy & Error Evaluation")
    print("=" * 70)

    # Locate sample PDF
    sample_candidates = [
        os.path.join(PROJECT_ROOT, "assets", "sample.pdf"),
        os.path.join(PROJECT_ROOT, "assets", "sample.pdf.pdf"),
    ]
    sample_path = next((p for p in sample_candidates if os.path.exists(p)), None)

    if not sample_path:
        print("❌ Error: sample.pdf benchmark file not found in assets/ directory.")
        sys.exit(1)

    print(f"📁 Benchmark Document: {os.path.basename(sample_path)}")
    print("⚙️ Evaluating with BALANCED configuration...\n")

    config = DedupConfig.from_preset("BALANCED")
    results = run_benchmark_on_pdf(sample_path, config=config)
    m = results["metrics"]

    print("+" + "-" * 42 + "+" + "-" * 25 + "+")
    print(f"| {'Metric':<40} | {'Value':<23} |")
    print("+" + "-" * 42 + "+" + "-" * 25 + "+")
    print(f"| {'Total Labeled Pairs Evaluated':<40} | {m['total_evaluations']:<23} |")
    print(f"| {'True Positives (Correct Duplicates)':<40} | {m['true_positives']:<23} |")
    print(f"| {'True Negatives (Correct Non-Duplicates)':<40} | {m['true_negatives']:<23} |")
    print(f"| {'False Positives (Wrongly Flagged)':<40} | {m['false_positives']:<23} |")
    print(f"| {'False Negatives (Missed Duplicates)':<40} | {m['false_negatives']:<23} |")
    print("+" + "-" * 42 + "+" + "-" * 25 + "+")
    print(f"| {'🎯 Precision (Purity)':<40} | {m['precision'] * 100:.2f}%{'':<17} |")
    print(f"| {'🔍 Recall (Coverage)':<40} | {m['recall'] * 100:.2f}%{'':<17} |")
    print(f"| {'⚖️ F1-Score (Harmonic Mean)':<40} | {m['f1_score'] * 100:.2f}%{'':<17} |")
    print(f"| {'🛡️ False Positive Rate (FPR)':<40} | {m['false_positive_rate'] * 100:.2f}%{'':<17} |")
    print(f"| {'🏆 Overall Accuracy':<40} | {m['accuracy'] * 100:.2f}%{'':<17} |")
    print("+" + "-" * 42 + "+" + "-" * 25 + "+\n")

    # Save results to data/
    out_dir = os.path.join(PROJECT_ROOT, "data")
    os.makedirs(out_dir, exist_ok=True)
    out_file = os.path.join(out_dir, "benchmark_accuracy.json")
    with open(out_file, "w") as f:
        json.dump(results, f, indent=2)

    print(f"✅ Benchmark results saved to {out_file}\n")


if __name__ == "__main__":
    main()

