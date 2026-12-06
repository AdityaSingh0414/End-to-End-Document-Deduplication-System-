"""Project paths and the settings shared by the UI, API, and deduplication engine."""

import os
from pathlib import Path
from dataclasses import dataclass

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "dedup.db"
ASSETS_DIR = BASE_DIR / "assets"

os.makedirs(UPLOADS_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)


@dataclass
class DedupConfig:
    """Controls rendering and matching; presets provide ready-to-use accuracy/speed tradeoffs."""

    # Page Rendering
    render_dpi: int = 150

    # pHash Thresholds
    phash_duplicate_threshold: int = 10
    phash_reject_threshold: int = 22

    # A-KAZE Feature Matching
    akaze_image_size: int = 512
    max_akaze_descriptors: int = 800
    lowe_ratio: float = 0.60
    min_akaze_matches: int = 35

    # OCR / Text Similarity
    enable_ocr: bool = True
    text_similarity_weight: float = 0.2

    # Candidate Pair Selection (Phase 2 scalability)
    # Number of pHash bands used by the multi-index bucketing fallback.
    phash_index_chunks: int = 8
    # Corpora at or below this page count use a full (vectorised) Hamming
    # pre-filter, which is cheap and guarantees no duplicate is missed.
    max_exhaustive_pages: int = 300

    # Presets
    mode: str = "BALANCED"  # "FAST", "BALANCED", "HIGH_ACCURACY"

    PRESET_ALIASES = {
        "FAST": "FAST",
        "BALANCED": "BALANCED",
        "HIGH_ACCURACY": "HIGH_ACCURACY",
        "HIGHACCURACY": "HIGH_ACCURACY",
        "HIGH ACCURACY": "HIGH_ACCURACY",
    }

    @classmethod
    def normalize_mode(cls, mode: str) -> str:
        """Normalises user-supplied preset names ("HIGH ACCURACY", "high-accuracy", ...)."""
        if not mode:
            return "BALANCED"
        key = str(mode).strip().upper().replace("-", "_").replace(" ", "_")
        # Collapse repeated underscores introduced by mixed separators
        while "__" in key:
            key = key.replace("__", "_")
        return cls.PRESET_ALIASES.get(key, cls.PRESET_ALIASES.get(key.replace("_", ""), "BALANCED"))

    @classmethod
    def from_preset(cls, mode: str = "BALANCED") -> "DedupConfig":
        """Create a fresh configuration using the named FAST, BALANCED, or HIGH_ACCURACY profile."""
        mode_upper = cls.normalize_mode(mode)
        if mode_upper == "FAST":
            return cls(
                render_dpi=120,
                phash_duplicate_threshold=12,
                phash_reject_threshold=18,
                akaze_image_size=384,
                max_akaze_descriptors=400,
                lowe_ratio=0.65,
                min_akaze_matches=25,
                mode="FAST",
            )
        elif mode_upper == "HIGH_ACCURACY":
            return cls(
                render_dpi=180,
                phash_duplicate_threshold=8,
                phash_reject_threshold=26,
                akaze_image_size=512,
                max_akaze_descriptors=1200,
                lowe_ratio=0.55,
                min_akaze_matches=40,
                mode="HIGH_ACCURACY",
            )
        else:  # BALANCED default
            return cls(
                render_dpi=150,
                phash_duplicate_threshold=10,
                phash_reject_threshold=22,
                akaze_image_size=512,
                max_akaze_descriptors=800,
                lowe_ratio=0.60,
                min_akaze_matches=35,
                mode="BALANCED",
            )


DEFAULT_CONFIG = DedupConfig.from_preset("BALANCED")
