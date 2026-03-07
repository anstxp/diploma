"""CHEM narrative layer — turns signals into human-readable stories."""
from .narrative_engine import (
    NarrativeReport,
    NarrativeStory,
    build_narrative,
    load_clusters,
    chrome,
)

__all__ = [
    "NarrativeReport", "NarrativeStory",
    "build_narrative", "load_clusters", "chrome",
]
