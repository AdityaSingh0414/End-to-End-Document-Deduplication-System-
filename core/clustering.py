"""Group pairwise duplicate decisions into stable connected-component clusters."""

from collections import defaultdict
from typing import List, Dict, Tuple, Any


class UnionFind:
    """
    Disjoint Set Union (DSU) data structure with:
    - Path compression
    - Union by rank
    Deterministic clustering of elements.
    """

    def __init__(self, elements: List[Any]):
        self.parent = {e: e for e in elements}
        self.rank = {e: 0 for e in elements}

    def find(self, x: Any) -> Any:
        if self.parent[x] != x:
            self.parent[x] = self.find(self.parent[x])
        return self.parent[x]

    def union(self, a: Any, b: Any) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if self.rank[ra] < self.rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1
        return True

    def get_clusters(self, min_size: int = 2) -> Dict[Any, List[Any]]:
        """Returns map of {root: [members]} for all sets with size >= min_size."""
        groups = defaultdict(list)
        # Sort elements for deterministic order
        for e in sorted(self.parent.keys()):
            groups[self.find(e)].append(e)
        return {r: sorted(m) for r, m in groups.items() if len(m) >= min_size}


def cluster_pages(
    page_ids: List[int],
    duplicate_pairs: List[Tuple[int, int]],
) -> List[List[int]]:
    """
    Organizes page IDs into duplicate clusters using Union-Find.
    Returns list of clusters (each cluster is a list of page_ids, sorted by size descending).
    """
    dsu = UnionFind(page_ids)
    for a, b in duplicate_pairs:
        dsu.union(a, b)

    raw_clusters = dsu.get_clusters(min_size=2)
    # Sort clusters deterministically: largest clusters first, then lowest root ID
    sorted_clusters = sorted(
        raw_clusters.values(),
        key=lambda cluster: (-len(cluster), cluster[0]),
    )
    return sorted_clusters
