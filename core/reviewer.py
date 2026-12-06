"""Build the human-review queue and update duplicate clusters after reviewer decisions."""

from datetime import datetime, timezone
from typing import List, Dict, Any
from database.db import get_db
from database.models import ClusterMember, DuplicateCluster, PageRecord


def get_review_queue(session_id: int) -> List[Dict[str, Any]]:
    """
    Retrieves pending review items prioritised by:
    1. LOW confidence
    2. MEDIUM confidence
    3. HIGH / VERY HIGH confidence

    The first (representative) member of every cluster is excluded: it is used as
    the reference page the remaining candidates are compared against, so asking a
    reviewer to validate it against itself would be meaningless.
    """
    queue = []
    with get_db() as db:
        clusters = (
            db.query(DuplicateCluster)
            .filter(DuplicateCluster.session_id == session_id)
            .order_by(DuplicateCluster.cluster_index)
            .all()
        )

        for cluster in clusters:
            active_members = [m for m in cluster.members if m.active]
            if len(active_members) < 2:
                continue  # Nothing to validate in a disbanded cluster.

            representative_id = active_members[0].id
            for m in active_members:
                if m.id == representative_id or m.review_status != "PENDING":
                    continue

                page = db.query(PageRecord).filter(PageRecord.id == m.page_id).first()
                if not page or page.document is None:
                    continue

                conf = m.confidence
                priority = 1 if conf == "LOW" else 2 if conf == "MEDIUM" else 3

                queue.append({
                    "member_id": m.id,
                    "cluster_id": m.cluster_id,
                    "cluster_index": cluster.cluster_index,
                    "page_id": page.id,
                    "pdf_filename": page.document.filename,
                    "pdf_path": page.document.file_path,
                    "page_number": page.page_number,
                    "match_stage": m.match_stage,
                    "phash_distance": m.phash_distance,
                    "akaze_matches": m.akaze_matches,
                    "similarity_score": m.similarity_score,
                    "confidence": m.confidence,
                    "priority": priority,
                })

    # Sort queue by priority ascending, then similarity descending
    queue.sort(key=lambda x: (x["priority"], -x["similarity_score"]))
    return queue


def update_member_review_status(
    member_id: int,
    status: str,  # "CONFIRMED_DUPLICATE" or "NOT_DUPLICATE"
) -> bool:
    """Updates the review status and active flag for a cluster member."""
    with get_db() as db:
        member = db.query(ClusterMember).filter(ClusterMember.id == member_id).first()
        if not member:
            return False

        member.review_status = status
        member.reviewed_at = datetime.now(timezone.utc)
        member.active = status != "NOT_DUPLICATE"
        return True


def recalculate_clusters_for_session(session_id: int):
    """
    Rebuilds cluster structures after user reviews.
    Clusters left with fewer than two active members are disbanded (they no longer
    represent a duplicate relationship) and the survivors are re-numbered so the
    UI never displays gaps such as "#2, #5, #9".
    """
    with get_db() as db:
        clusters = (
            db.query(DuplicateCluster)
            .filter(DuplicateCluster.session_id == session_id)
            .order_by(DuplicateCluster.cluster_index)
            .all()
        )

        survivors = []
        for cl in clusters:
            active_members = [m for m in cl.members if m.active]
            if len(active_members) < 2:
                db.delete(cl)
                db.flush()
            else:
                survivors.append(cl)

        for new_index, cl in enumerate(survivors, start=1):
            cl.cluster_index = new_index

