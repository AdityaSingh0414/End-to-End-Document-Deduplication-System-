"""Check Union-Find operations and the stable ordering of duplicate-page clusters."""

from core.clustering import UnionFind, cluster_pages


def test_union_find_basic():
    elements = [1, 2, 3, 4, 5]
    uf = UnionFind(elements)

    # Union (1, 2) and (2, 3)
    uf.union(1, 2)
    uf.union(2, 3)

    assert uf.find(1) == uf.find(3)
    assert uf.find(1) != uf.find(4)


def test_union_find_get_clusters():
    elements = [1, 2, 3, 4, 5, 6]
    uf = UnionFind(elements)

    uf.union(1, 2)
    uf.union(2, 3)
    uf.union(4, 5)
    # 6 is alone

    clusters = uf.get_clusters(min_size=2)
    # Expect 2 clusters: {1, 2, 3} and {4, 5}
    assert len(clusters) == 2
    sizes = sorted([len(m) for m in clusters.values()])
    assert sizes == [2, 3]


def test_cluster_pages_deterministic():
    page_ids = [10, 20, 30, 40, 50]
    duplicate_pairs = [(10, 20), (20, 30), (40, 50)]

    res = cluster_pages(page_ids, duplicate_pairs)
    assert len(res) == 2
    # Largest cluster should come first
    assert len(res[0]) == 3
    assert res[0] == [10, 20, 30]
    assert len(res[1]) == 2
    assert res[1] == [40, 50]
