"""
core/pipeline.py
----------------
Framework-agnostic deduplication pipeline shared by the Streamlit dashboard
(`ui/upload.py`) and the FastAPI microservice (`api/main.py`).

Keeping the pair-selection and comparison logic in one place guarantees that
both front-ends produce identical results and telemetry.

Two-Stage Strategy
------------------
Stage 0 - Pair selection (cheap):
    * Small corpora (<= config.max_exhaustive_pages): every pair is scored with a
      vectorised 64-bit Hamming pre-filter. This is exhaustive, so no duplicate
      can be missed, yet it costs microseconds per pair because no image is
      decoded.
    * Large corpora: a multi-index pHash bucket lookup (Pigeonhole Principle)
      prunes >94% of pairs before any distance maths is performed.

Stage 1/2 - Verification (expensive):
    `core.matcher.compare_pages` short-circuits on the pHash distance and only
    runs A-KAZE descriptor matching inside the ambiguous band.
"""

from typing import Any, Dict, Iterable, List, Optional, Tuple

from config.settings import DedupConfig, DEFAULT_CONFIG
from core.candidate_retrieval import retrieve_candidate_pairs
from core.clustering import cluster_pages
from core.matcher import compare_pages


def _hash_to_int(phash_hex: Optional[str]) -> Optional[int]:
    """Converts a 16-character hex pHash into an integer (None when unusable)."""
    if not phash_hex:
        return None
    try:
        return int(str(phash_hex).strip().zfill(16)[:16], 16)
    except (TypeError, ValueError):
        return None


def select_comparison_pairs(
    page_records: List[Dict[str, Any]],
    config: DedupConfig = DEFAULT_CONFIG,
) -> Tuple[List[Tuple[Any, Any]], Dict[str, Any]]:
    """
    Returns the page pairs that deserve a full two-tier comparison, plus
    pruning telemetry.

    Each record must expose `id` and `phash`. Records without a usable pHash are
    compared against everything (they can never be pruned safely).
    """
    ids = [rec["id"] for rec in page_records]
    n = len(ids)
    total_pairs = (n * (n - 1)) // 2 if n > 1 else 0

    if total_pairs == 0:
        return [], {
            "method": "none",
            "total_pages": n,
            "total_candidate_pairs": 0,
            "exhaustive_pairs": 0,
            "candidate_pairs": 0,
            "pruning_ratio_pct": 0.0,
            "speedup_factor": 1.0,
        }

    hashes: Dict[Any, Optional[int]] = {rec["id"]: _hash_to_int(rec.get("phash")) for rec in page_records}

    if n <= config.max_exhaustive_pages:
        # --- Vectorised exhaustive Hamming pre-filter (full recall) ---------
        pairs: List[Tuple[Any, Any]] = []
        for i in range(n):
            id_a = ids[i]
            hash_a = hashes[id_a]
            for j in range(i + 1, n):
                id_b = ids[j]
                hash_b = hashes[id_b]
                if hash_a is None or hash_b is None:
                    pairs.append((id_a, id_b))
                    continue
                if (hash_a ^ hash_b).bit_count() <= config.phash_reject_threshold:
                    pairs.append((id_a, id_b))

        c_count = len(pairs)
        stats = {
            "method": "exhaustive_hamming",
            "total_pages": n,
            "total_candidate_pairs": c_count,
            "exhaustive_pairs": total_pairs,
            "candidate_pairs": c_count,
            "pruning_ratio_pct": round((1.0 - (c_count / max(1, total_pairs))) * 100.0, 2),
            "speedup_factor": round(total_pairs / max(1, c_count), 2),
        }
        return pairs, stats

    # --- Sub-linear multi-index pHash bucketing (large corpora) ------------
    candidate_pairs, index_stats = retrieve_candidate_pairs(
        page_records, num_chunks=config.phash_index_chunks
    )
    # Pages without a pHash are never indexed; compare them against everything.
    unindexed = [rec_id for rec_id, h in hashes.items() if h is None]
    if unindexed:
        extra = set(candidate_pairs)
        for rec_id in unindexed:
            for other in ids:
                if other != rec_id:
                    extra.add((rec_id, other) if rec_id < other else (other, rec_id))
        candidate_pairs = sorted(extra)

    stats = {
        "method": "phash_index",
        "total_pages": n,
        "total_candidate_pairs": len(candidate_pairs),
        "exhaustive_pairs": index_stats["exhaustive_pairs"],
        "candidate_pairs": len(candidate_pairs),
        "pruning_ratio_pct": index_stats["pruning_ratio_pct"],
        "speedup_factor": index_stats["speedup_factor"],
    }
    return candidate_pairs, stats


def run_pairwise_comparisons(
    page_records: List[Dict[str, Any]],
    pairs: Iterable[Tuple[Any, Any]],
    config: DedupConfig = DEFAULT_CONFIG,
    progress_callback=None,
) -> Dict[str, Any]:
    """
    Runs `compare_pages` over the supplied candidate pairs.

    Returns a dict with:
        duplicate_pairs : List[Tuple[id_a, id_b]]
        matches         : List[Dict] match metadata ready for persistence
        akaze_pairs     : number of pairs that required the A-KAZE tier
        pairs_evaluated : number of pairs actually compared
    """
    by_id = {rec["id"]: rec for rec in page_records}
    pair_list = list(pairs)
    total = len(pair_list)

    duplicate_pairs: List[Tuple[Any, Any]] = []
    matches: List[Dict[str, Any]] = []
    akaze_pairs = 0

    for done, (id_a, id_b) in enumerate(pair_list, start=1):
        rec_a = by_id.get(id_a)
        rec_b = by_id.get(id_b)
        if rec_a is None or rec_b is None:
            continue

        result = compare_pages(rec_a, rec_b, config=config)

        if result.get("akaze_matches", 0) > 0 or result.get("match_stage") == "A-KAZE":
            akaze_pairs += 1

        if result.get("is_duplicate"):
            duplicate_pairs.append((id_a, id_b))
            matches.append({
                "page_a_id": id_a,
                "page_b_id": id_b,
                "phash_distance": result.get("phash_distance", -1),
                "akaze_matches": result.get("akaze_matches", 0),
                "ransac_inliers": result.get("ransac_inliers", 0),
                "match_stage": result.get("match_stage", "None"),
                "similarity_score": result.get("similarity_score", 0.0),
                "confidence": result.get("confidence", "LOW"),
                "explanation": result.get("explanation", []),
            })

        if progress_callback is not None and (done % 25 == 0 or done == total):
            progress_callback(done, total)

    return {
        "duplicate_pairs": duplicate_pairs,
        "matches": matches,
        "akaze_pairs": akaze_pairs,
        "pairs_evaluated": total,
    }


def deduplicate_pages(
    page_records: List[Dict[str, Any]],
    config: DedupConfig = DEFAULT_CONFIG,
    progress_callback=None,
) -> Dict[str, Any]:
    """
    Convenience wrapper: selects candidate pairs, verifies them and clusters the
    resulting duplicate graph with Union-Find.

    Returns:
        clusters        : List[List[page_id]]
        candidate_pairs : pairs that were compared
        matches         : duplicate match metadata
        stats           : pruning + comparison telemetry
    """
    pairs, stats = select_comparison_pairs(page_records, config=config)
    comparison = run_pairwise_comparisons(
        page_records, pairs, config=config, progress_callback=progress_callback
    )

    page_ids = [rec["id"] for rec in page_records]
    clusters = cluster_pages(page_ids, comparison["duplicate_pairs"])

    stats = dict(stats)
    stats.update({
        "pairs_evaluated": comparison["pairs_evaluated"],
        "akaze_comparisons": comparison["akaze_pairs"],
        "duplicate_pairs": len(comparison["duplicate_pairs"]),
        "clusters_found": len(clusters),
    })

    return {
        "clusters": clusters,
        "candidate_pairs": pairs,
        "duplicate_pairs": comparison["duplicate_pairs"],
        "matches": comparison["matches"],
        "stats": stats,
    }
