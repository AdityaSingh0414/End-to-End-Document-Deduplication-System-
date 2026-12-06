"""
core/candidate_retrieval.py
---------------------------
Sub-linear O(N) Candidate Pair Retrieval using Multi-Index pHash Chunk Bucketing.

Why Candidate Retrieval?
------------------------
For a document archive with N pages, testing every possible pair requires:
    Total Pairs = N * (N - 1) / 2  --> O(N^2) complexity.

For 1,000 pages = ~500,000 comparisons.
For 10,000 pages = ~50,000,000 comparisons.

Exhaustive comparison quickly becomes a bottleneck.

The Solution: Multi-Index Hash Bucketing (The Pigeonhole Principle)
------------------------------------------------------------------
A 64-bit perceptual hash (pHash) can be divided into 4 bands of 16 bits each:
    Hash = [Band 1 (16b) | Band 2 (16b) | Band 3 (16b) | Band 4 (16b)]

By the Pigeonhole Principle:
- If two pages are visually near-identical with Hamming distance <= 3,
  at least ONE of their 4 bands MUST be 100% identical!
- If Hamming distance <= 7, dividing into 8 bands of 8 bits guarantees
  at least ONE 8-bit chunk matches 100%.

We index each page's chunks into a hash map:
    band_id_and_value -> set of page_ids

Only pages colliding in at least one band are retrieved as candidates for deep matching.
This prunes away >95% of pairwise comparisons before any distance math is performed!
"""

from typing import Dict, List, Tuple, Set, Any
from collections import defaultdict


def split_phash_into_chunks(phash_hex: str, num_chunks: int = 4) -> List[int]:
    """
    Splits a 16-character (64-bit) hex pHash into integer chunks.
    Example: 16 hex chars / 4 chunks = 4 hex chars (16 bits) per chunk.
    """
    if not phash_hex or len(phash_hex) < 16:
        return []

    # Ensure 16-hex length
    clean_hex = phash_hex.strip().zfill(16)[:16]
    chunk_len = len(clean_hex) // num_chunks
    chunks = []
    for i in range(num_chunks):
        sub = clean_hex[i * chunk_len : (i + 1) * chunk_len]
        chunks.append(int(sub, 16))
    return chunks


class CandidateIndex:
    """
    Inverted Index that maps pHash sub-chunks to page identifiers.
    Enables sub-linear O(N) duplicate candidate retrieval.
    """

    def __init__(self, num_chunks: int = 4):
        self.num_chunks = num_chunks
        # Table maps (chunk_index, chunk_value) -> set of page_ids
        self.buckets: Dict[Tuple[int, int], Set[Any]] = defaultdict(set)
        self.page_hashes: Dict[Any, str] = {}

    def insert(self, page_id: Any, phash_hex: str):
        """Indexes a page's pHash chunks."""
        self.page_hashes[page_id] = phash_hex
        chunks = split_phash_into_chunks(phash_hex, self.num_chunks)
        for chunk_idx, val in enumerate(chunks):
            self.buckets[(chunk_idx, val)].add(page_id)

    def query_candidates_for_page(self, page_id: Any) -> Set[Any]:
        """
        Retrieves all other page IDs that share at least one matching pHash chunk with page_id.
        """
        phash_hex = self.page_hashes.get(page_id)
        if not phash_hex:
            return set()

        chunks = split_phash_into_chunks(phash_hex, self.num_chunks)
        candidates = set()
        for chunk_idx, val in enumerate(chunks):
            colliding_ids = self.buckets.get((chunk_idx, val), set())
            candidates.update(colliding_ids)

        # Remove self
        candidates.discard(page_id)
        return candidates

    def get_all_candidate_pairs(self) -> List[Tuple[Any, Any]]:
        """
        Extracts all unique (page_a, page_b) candidate pairs across the entire index.
        Eliminates duplicate pairs and guarantees page_a < page_b.
        """
        candidate_pairs = set()
        for (chunk_idx, val), page_set in self.buckets.items():
            if len(page_set) > 1:
                page_list = sorted(list(page_set))
                for i in range(len(page_list)):
                    for j in range(i + 1, len(page_list)):
                        candidate_pairs.add((page_list[i], page_list[j]))
        return sorted(list(candidate_pairs))


def retrieve_candidate_pairs(
    page_records: List[Dict[str, Any]],
    num_chunks: int = 4,
) -> Tuple[List[Tuple[Any, Any]], Dict[str, Any]]:
    """
    Convenience function: Takes a list of page records with 'id' and 'phash',
    indexes them, and returns candidate pairs with reduction statistics.

    Returns:
    --------
    candidate_pairs (List of (id_a, id_b))
    stats (dict with total_pages, exhaustive_pairs, candidate_pairs, pruning_ratio_pct)
    """
    n = len(page_records)
    exhaustive_pairs = (n * (n - 1)) // 2

    index = CandidateIndex(num_chunks=num_chunks)
    for p in page_records:
        if p.get("phash"):
            index.insert(p["id"], p["phash"])

    candidate_pairs = index.get_all_candidate_pairs()
    c_count = len(candidate_pairs)
    pruning_pct = round((1.0 - (c_count / max(1, exhaustive_pairs))) * 100.0, 2)

    stats = {
        "total_pages": n,
        "exhaustive_pairs": exhaustive_pairs,
        "candidate_pairs": c_count,
        "pruning_ratio_pct": pruning_pct,
        "speedup_factor": round(exhaustive_pairs / max(1, c_count), 2),
    }

    return candidate_pairs, stats
