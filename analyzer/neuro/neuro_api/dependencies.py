"""
DI dependencies for HEMAX_NEURO API.
"""
from __future__ import annotations

import logging
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Optional

from fastapi import Header, Request

logger = logging.getLogger("neuro.neuro_api")

# Path to the trained model checkpoint
DEFAULT_MODEL_PATH = Path(__file__).parent / "weights" / "model.pt"

def get_request_id(x_request_id: Optional[str] = Header(default=None)) -> str:
    """Honor incoming X-Request-ID or generate a new UUID."""
    return x_request_id or str(uuid.uuid4())

@lru_cache(maxsize=1)
def get_predictor():
    """
    Singleton predictor (loaded once per process).

    Lazy-loaded on first call so import-time doesn't pay PyTorch cost.
    Cached so the model file is read into memory exactly once per worker.
    """
    from .neuro.inference import NeuroPredictor
    logger.info(f"Loading risk predictor from {DEFAULT_MODEL_PATH}")
    predictor = NeuroPredictor(DEFAULT_MODEL_PATH)
    logger.info(f"Risk predictor loaded: {len(predictor.target_names)} tasks, "
                f"{len(predictor.feature_names)} features")
    return predictor
