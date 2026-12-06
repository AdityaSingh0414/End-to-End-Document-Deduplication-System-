"""Convert pairwise match records into a downloadable CSV byte stream."""

import io
import pandas as pd
from typing import List, Dict, Any


def generate_csv_bytes(matches_data: List[Dict[str, Any]]) -> bytes:
    """
    Generates a CSV byte stream containing detailed pairwise duplicate match records.
    Columns:
      document_a, page_a, document_b, page_b, phash_distance, akaze_matches,
      similarity_score, confidence, match_stage, review_status
    """
    if not matches_data:
        df = pd.DataFrame(columns=[
            "document_a", "page_a", "document_b", "page_b",
            "phash_distance", "akaze_matches", "similarity_score",
            "confidence", "match_stage", "review_status"
        ])
    else:
        df = pd.DataFrame(matches_data)

    csv_buffer = io.StringIO()
    df.to_csv(csv_buffer, index=False)
    return csv_buffer.getvalue().encode("utf-8")
