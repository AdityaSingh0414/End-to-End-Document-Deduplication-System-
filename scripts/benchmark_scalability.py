"""
scripts/benchmark_scalability.py
--------------------------------
CLI script to benchmark scalability, RAM usage, and candidate retrieval efficiency.

Measures:
---------
1. Peak RAM footprint (MB) during page rasterization and fingerprint extraction (tracemalloc).
2. Processing speed and throughput (pages/sec).
3. Exhaustive comparisons O(N^2) vs. Candidate Retrieval O(N).
4. Memory savings: In-Memory Descriptor Signatures vs. Raw Disk Image Bloat.

Usage:
------
    python scripts/benchmark_scalability.py
"""

import os
import sys
import time
import tracemalloc

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.pdf_processor import get_page_count
from core.fingerprint import create_page_fingerprint
from core.candidate_retrieval import retrieve_candidate_pairs
from config.settings import DedupConfig


def run_scalability_benchmark():
    print("=" * 70)
    print("⚡ Phase 2: Scalability, Memory & Candidate Retrieval Benchmark")
    print("=" * 70)

    sample_candidates = [
        os.path.join(PROJECT_ROOT, "assets", "sample.pdf"),
        os.path.join(PROJECT_ROOT, "assets", "sample.pdf.pdf"),
    ]
    sample_path = next((p for p in sample_candidates if os.path.exists(p)), None)

    if not sample_path:
        print("❌ Error: sample.pdf benchmark file not found in assets/ directory.")
        sys.exit(1)

    total_pages = get_page_count(sample_path)
    print(f"📁 Benchmark File: {os.path.basename(sample_path)} ({total_pages} pages)")
    print("🚀 Profiling execution time and peak memory footprint with tracemalloc...\n")

    cfg = DedupConfig.from_preset("BALANCED")

    # Start Memory Profiling
    tracemalloc.start()
    start_time = time.perf_counter()

    # Process all pages in RAM
    page_records = []
    total_des_bytes = 0

    for i in range(1, total_pages + 1):
        fp = create_page_fingerprint(
            pdf_path=sample_path,
            page_number=i,
            dpi=cfg.render_dpi,
            akaze_size=cfg.akaze_image_size,
            max_descriptors=cfg.max_akaze_descriptors,
            extract_text=True,
        )
        page_records.append({
            "id": i,
            "phash": fp["phash"],
            "akaze_shape": fp["akaze_shape"],
        })
        if fp.get("akaze_des"):
            total_des_bytes += len(fp["akaze_des"])

    elapsed = time.perf_counter() - start_time
    current_ram, peak_ram = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    peak_ram_mb = round(peak_ram / (1024 * 1024), 2)
    throughput = round(total_pages / elapsed, 2) if elapsed > 0 else 0.0

    # Benchmark Candidate Retrieval
    _, stats = retrieve_candidate_pairs(page_records, num_chunks=4)

    # Calculate storage footprint: Raw PNGs vs Mathematical Vectors
    # At 150 DPI, an A4 page uncompressed raw RGB pixmap is ~8.5 MB, JPEG is ~350 KB
    est_raw_images_mb = round((total_pages * 350) / 1024, 2)
    vector_storage_kb = round(total_des_bytes / 1024, 2)
    storage_savings_pct = round((1.0 - (vector_storage_kb / (est_raw_images_mb * 1024))) * 100.0, 1)

    print("+" + "-" * 42 + "+" + "-" * 25 + "+")
    print(f"| {'Performance & Scalability Metric':<40} | {'Result':<23} |")
    print("+" + "-" * 42 + "+" + "-" * 25 + "+")
    print(f"| {'Total Pages Processed':<40} | {total_pages} pages{'':<15} |")
    print(f"| {'Total Wall-Clock Processing Time':<40} | {elapsed:.2f} seconds{'':<11} |")
    print(f"| {'⚡ Processing Throughput':<40} | {throughput} pages/sec{'':<10} |")
    print(f"| {'🧠 Peak RAM Allocation':<40} | {peak_ram_mb} MB{'':<18} |")
    print(f"| {'Avg RAM per Page':<40} | {peak_ram_mb / total_pages:.2f} MB/page{'':<13} |")
    print("+" + "-" * 42 + "+" + "-" * 25 + "+")
    print(f"| {'Exhaustive Comparisons O(N^2)':<40} | {stats['exhaustive_pairs']} pairs{'':<15} |")
    print(f"| {'Filtered Candidate Pairs O(N)':<40} | {stats['candidate_pairs']} pairs{'':<15} |")
    print(f"| {'🚀 Search Space Pruning Ratio':<40} | {stats['pruning_ratio_pct']}% pruned{'':<10} |")
    print(f"| {'⚡ Algorithmic Speedup Factor':<40} | {stats['speedup_factor']}x faster{'':<13} |")
    print("+" + "-" * 42 + "+" + "-" * 25 + "+")
    print(f"| {'Saved Disk Bloat vs Temp Images':<40} | ~{est_raw_images_mb} MB saved{'':<11} |")
    print(f"| {'Pure Signature Vector Footprint':<40} | {vector_storage_kb} KB total{'':<12} |")
    print(f"| {'💾 Storage Footprint Reduction':<40} | {storage_savings_pct}% smaller{'':<11} |")
    print("+" + "-" * 42 + "+" + "-" * 25 + "+\n")


if __name__ == "__main__":
    run_scalability_benchmark()

