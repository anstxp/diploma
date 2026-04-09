"""
train/promote_to_production.py — install v2 model as the active production model
====================================================================================

Steps:
  1. Read model_out/model.pt and inject target_stats from
     data_processed/target_stats.json (the v2 save_model() call did
     not include it; NeuroPredictor requires it at startup).
  2. Backup neuro_api/weights/ to neuro_api/weights.v1.<timestamp>/
  3. Write the repackaged v2 model.pt into neuro_api/weights/
  4. NOTE about isotonic_params.json: the v2 training pipeline did NOT
     refit isotonic calibration on rare events (only temperature
     scaling, which is sufficient for the new feature set). The v1
     isotonic_params is for v1 only — using it with v2 would APPLY
     WRONG corrections. We therefore SKIP isotonic for v2; the
     predictor logs a warning and falls back to raw temperature-scaled
     probabilities, which is what we want.

After this script, restart the container:
    docker compose up -d --build --force-recreate neuro-api

RUN
---
    cd neuro
    python -m train.promote_to_production

To roll back to v1:
    cd neuro
    python -m train.promote_to_production --rollback
"""
from __future__ import annotations

import argparse
import datetime
import json
import logging
import shutil
import sys
from pathlib import Path

import torch

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s  %(levelname)s  %(message)s")
log = logging.getLogger("promote")

ROOT = Path(__file__).parent.parent       # neuro/
V2_MODEL_DIR = ROOT / "model_out"
V2_DATA_DIR = ROOT / "data_processed"
WEIGHTS_DIR = ROOT / "neuro_api" / "weights"

def repackage_v2_model(src_model: Path, target_stats: dict, dst_model: Path) -> None:
    """Load v2 model.pt, inject target_stats into extras, save to dst."""
    log.info(f"Reading v2 model: {src_model}")
    payload = torch.load(src_model, map_location="cpu", weights_only=False)

    # Sanity — extras already contains what we need
    needed = {"feature_names", "target_names", "feature_stats"}
    have = set(payload.keys())
    missing = needed - have
    if missing:
        raise RuntimeError(f"v2 model.pt missing required keys: {missing}")

    # Inject target_stats from prepare_data_v2's output
    if "target_stats" in payload and payload["target_stats"]:
        log.info("  target_stats already in payload — keeping existing")
    else:
        log.info("  injecting target_stats from prepare_data_v2 output")
        payload["target_stats"] = target_stats

    # Sanity — target_stats covers all target_names
    tn = set(payload["target_names"])
    ts_keys = set(payload["target_stats"].keys())
    if not tn.issubset(ts_keys):
        miss = tn - ts_keys
        raise RuntimeError(
            f"target_stats missing entries for: {miss}. "
            f"Re-run prepare_data_v2 first."
        )

    # Tag for traceability
    payload["promoted_at"] = datetime.datetime.now().isoformat()
    payload.setdefault("model_version", "2.0")

    dst_model.parent.mkdir(parents=True, exist_ok=True)
    torch.save(payload, dst_model)
    size_mb = dst_model.stat().st_size / (1024 * 1024)
    log.info(f"✓ Wrote {dst_model} ({size_mb:.1f} MB)")

def promote() -> int:
    if not (V2_MODEL_DIR / "model.pt").exists():
        log.error(f"  ✗ v2 model not found: {V2_MODEL_DIR / 'model.pt'}")
        log.error(f"     Run: python -m train.train first")
        return 1
    if not (V2_DATA_DIR / "target_stats.json").exists():
        log.error(f"  ✗ v2 target_stats not found: {V2_DATA_DIR / 'target_stats.json'}")
        log.error(f"     Run: python -m train.prepare_data first")
        return 1

    log.info("=" * 70)
    log.info("  HEMAX_NEURO v2 — promotion to production")
    log.info("=" * 70)

    with open(V2_DATA_DIR / "target_stats.json") as f:
        target_stats = json.load(f)
    log.info(f"  target_stats keys: {sorted(target_stats.keys())}")

    # Step 1: backup
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = WEIGHTS_DIR.parent / f"weights.v1.{ts}"
    if WEIGHTS_DIR.exists() and any(WEIGHTS_DIR.iterdir()):
        log.info(f"Backing up current weights → {backup}")
        shutil.copytree(WEIGHTS_DIR, backup)
        log.info(f"  ✓ Backup contains: {sorted(p.name for p in backup.iterdir())}")
    else:
        log.warning("  No existing weights/ to back up — first install?")

    # Install model
    repackage_v2_model(
        V2_MODEL_DIR / "model.pt",
        target_stats,
        WEIGHTS_DIR / "model.pt",
    )

    # Step 4: write a marker so it's obvious which model is live
    marker = WEIGHTS_DIR / "MODEL_VERSION.txt"
    marker.write_text(
        f"v2 — promoted {datetime.datetime.now().isoformat()}\n"
        f"source: {V2_MODEL_DIR / 'model.pt'}\n"
        f"features: 57 (46 v1 base + 11 v2 new)\n"
        f"targets: 7 (5 v1 + 2 new: snore_high, trouble_sleeping_high)\n"
        f"backup of previous weights: {backup if WEIGHTS_DIR else 'n/a'}\n"
    )
    log.info(f"✓ Wrote marker: {marker.name}")

    log.info("=" * 70)
    log.info("✅ v2 PROMOTED TO PRODUCTION")
    log.info("=" * 70)
    log.info("")
    log.info("Next: restart the neuro-api container so it loads the new weights")
    log.info("")
    log.info("  cd ..   # back to hemax_analyzer/")
    log.info("  docker compose up -d --build --force-recreate neuro-api")
    log.info("")
    log.info("Verify with:")
    log.info("  docker logs hemax-neuro 2>&1 | grep -E 'Loading|target_names|features'")
    log.info("  curl http://127.0.0.1:8003/neuro/healthz")
    log.info("")
    log.info("Rollback if needed:")
    log.info(f"  python -m train.promote_to_production --rollback")
    return 0

def rollback() -> int:
    """Restore the most recent v1 backup."""
    log.info("=" * 70)
    log.info("  ROLLBACK to v1 weights")
    log.info("=" * 70)

    backups = sorted(WEIGHTS_DIR.parent.glob("weights.v1.*"))
    if not backups:
        log.error("  ✗ No backup found in neuro_api/weights.v1.*")
        return 1
    latest = backups[-1]
    log.info(f"Most recent backup: {latest}")

    # Remove current weights and restore
    if WEIGHTS_DIR.exists():
        shutil.rmtree(WEIGHTS_DIR)
    shutil.copytree(latest, WEIGHTS_DIR)
    log.info(f"✓ Restored from {latest}")
    log.info("")
    log.info("Now restart container:")
    log.info("  docker compose up -d --force-recreate neuro-api")
    return 0

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rollback", action="store_true",
                    help="Restore the most recent v1 backup instead of promoting v2")
    args = ap.parse_args()
    if args.rollback:
        return rollback()
    return promote()

if __name__ == "__main__":
    sys.exit(main())
