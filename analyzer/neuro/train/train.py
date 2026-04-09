"""
train/train.py — HEMAX_NEURO v2 training
================================================

Trains the production HemaxNeuroNet architecture on the v2 splits prepared
by `prepare_data.py`. Saves the resulting model to a SEPARATE output
directory so v1 stays available for direct comparison.

KEY POINT — same architecture, more features and more heads
------------------------------------------------------------
The HemaxNeuroNet config picks `n_features` and `target_names` from the
metadata JSON, so the same model class auto-adjusts:

    v1:  46 features  →  5 target heads   →  ~600k params
    v2:  57 features  →  7 target heads   →  ~620k params

That is intentional. The point of v2 is the DATA story (more informative
features, more clinically useful heads), not a different architecture.
If we changed the architecture too we couldn't attribute AUC gains.

INPUT:   data_processed/train.parquet, val.parquet, test.parquet
         data_processed/feature_stats.json, target_stats.json, metadata.json
OUTPUT:  model_out/model.pt
         model_out/metrics.json
         model_out/history.json

RUN
---
    cd neuro
    python -m train.train

Roughly 5-10 minutes on CPU, faster on GPU.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from neuro_api.neuro.model import HemaxNeuroNet, MaskedMultiTaskBCELoss, ModelConfig, save_model  # noqa: E402

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s  %(levelname)s  %(message)s")
log = logging.getLogger("train")

DATA_DIR = ROOT / "data_processed"
OUT_DIR = ROOT / "model_out"
OUT_DIR.mkdir(exist_ok=True)

class NeuroDataset(Dataset):
    """Yields (features, missing_mask, targets, target_mask) per sample."""
    def __init__(self, split_path: Path, feature_names: List[str],
                 target_names: List[str], feature_stats: Dict[str, Dict]):
        df = pd.read_parquet(split_path)
        self.feature_names = feature_names
        self.target_names = target_names
        self.means = np.array([feature_stats[f]["mean"] for f in feature_names], dtype=np.float32)
        self.stds = np.array([feature_stats[f]["std"] for f in feature_names], dtype=np.float32)
        self.stds = np.where(self.stds < 1e-6, 1.0, self.stds)

        feat_raw = df[feature_names].values.astype(np.float32)
        self.missing = np.isnan(feat_raw).astype(np.float32)
        feat_filled = np.where(np.isnan(feat_raw), self.means, feat_raw)
        self.features = np.clip((feat_filled - self.means) / self.stds, -5.0, 5.0)

        targets_raw = df[target_names].values.astype(np.float32)
        self.target_mask = (~np.isnan(targets_raw)).astype(np.float32)
        self.targets = np.where(np.isnan(targets_raw), 0.0, targets_raw)

    def __len__(self) -> int:
        return len(self.features)

    def __getitem__(self, idx: int):
        return (
            torch.from_numpy(self.features[idx]),
            torch.from_numpy(self.missing[idx]),
            torch.from_numpy(self.targets[idx]),
            torch.from_numpy(self.target_mask[idx]),
        )

def train_one_epoch(model, loader, loss_fn, optimizer, device):
    model.train()
    total_loss = 0.0
    n_batches = 0
    for feat, mask, tgt, tmask in loader:
        feat, mask, tgt, tmask = feat.to(device), mask.to(device), tgt.to(device), tmask.to(device)
        optimizer.zero_grad()
        loss, _ = loss_fn(model(feat, mask), tgt, tmask)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        optimizer.step()
        total_loss += loss.item()
        n_batches += 1
    return total_loss / max(n_batches, 1)

@torch.no_grad()
def evaluate(model, loader, loss_fn, device, target_names):
    """Return (mean_loss, per_task_loss, per_task_metrics, logits, targets, masks)."""
    model.eval()
    all_logits = {t: [] for t in target_names}
    all_targets = {t: [] for t in target_names}
    all_masks = {t: [] for t in target_names}
    total_loss = 0.0
    per_task_losses = {t: [] for t in target_names}
    n_batches = 0

    for feat, mask, tgt, tmask in loader:
        feat, mask, tgt, tmask = feat.to(device), mask.to(device), tgt.to(device), tmask.to(device)
        logits_dict = model(feat, mask)
        loss, ptl = loss_fn(logits_dict, tgt, tmask)
        total_loss += loss.item()
        n_batches += 1
        for i, t in enumerate(target_names):
            all_logits[t].append(logits_dict[t].cpu().numpy())
            all_targets[t].append(tgt[:, i].cpu().numpy())
            all_masks[t].append(tmask[:, i].cpu().numpy())
            if not np.isnan(ptl[t]):
                per_task_losses[t].append(ptl[t])

    metrics = {}
    for t in target_names:
        logits = np.concatenate(all_logits[t])
        targets = np.concatenate(all_targets[t])
        masks = np.concatenate(all_masks[t]).astype(bool)
        if masks.sum() < 2 or targets[masks].sum() == 0:
            metrics[t] = {"auc": float("nan"), "auprc": float("nan"),
                          "brier": float("nan"), "n": int(masks.sum())}
            continue
        probs = 1.0 / (1.0 + np.exp(-logits))
        try:
            auc = roc_auc_score(targets[masks], probs[masks])
        except ValueError:
            auc = float("nan")
        try:
            auprc = average_precision_score(targets[masks], probs[masks])
        except ValueError:
            auprc = float("nan")
        brier = brier_score_loss(targets[masks], probs[masks])
        metrics[t] = {"auc": float(auc), "auprc": float(auprc),
                      "brier": float(brier), "n": int(masks.sum()),
                      "n_pos": int(targets[masks].sum())}

    avg_loss = total_loss / max(n_batches, 1)
    avg_per_task = {t: (np.mean(v) if v else float("nan"))
                    for t, v in per_task_losses.items()}
    return avg_loss, avg_per_task, metrics, all_logits, all_targets, all_masks

def calibrate_temperatures(model, val_loader, device, target_names) -> torch.Tensor:
    """Per-task temperature scaling on the validation set (LBFGS on NLL)."""
    log.info("Calibrating temperatures on val set...")
    model.eval()
    all_logits = {t: [] for t in target_names}
    all_targets = {t: [] for t in target_names}
    all_masks = {t: [] for t in target_names}
    with torch.no_grad():
        for feat, mask, tgt, tmask in val_loader:
            feat, mask, tgt, tmask = feat.to(device), mask.to(device), tgt.to(device), tmask.to(device)
            logits_dict = model(feat, mask, apply_temperature=False)
            for i, t in enumerate(target_names):
                all_logits[t].append(logits_dict[t].cpu())
                all_targets[t].append(tgt[:, i].cpu())
                all_masks[t].append(tmask[:, i].cpu())

    temperatures = torch.ones(len(target_names))
    for i, t in enumerate(target_names):
        logits = torch.cat(all_logits[t])
        targets = torch.cat(all_targets[t])
        masks = torch.cat(all_masks[t]).bool()
        if masks.sum() < 100 or targets[masks].sum() == 0:
            continue
        T = torch.ones(1, requires_grad=True)
        opt = torch.optim.LBFGS([T], lr=0.01, max_iter=50)
        valid_logits = logits[masks]
        valid_targets = targets[masks]

        def closure():
            opt.zero_grad()
            scaled = valid_logits / T.clamp(min=0.1)
            loss = nn.functional.binary_cross_entropy_with_logits(scaled, valid_targets)
            loss.backward()
            return loss

        opt.step(closure)
        temperatures[i] = max(0.1, float(T.detach().item()))
        log.info(f"   {t}: T = {temperatures[i]:.3f}")
    return temperatures

def main():
    log.info("=" * 70)
    log.info("HEMAX_NEURO v2 — training (extended features + new heads)")
    log.info(f"  Data:   {DATA_DIR}")
    log.info(f"  Output: {OUT_DIR}")
    log.info("=" * 70)

    if not (DATA_DIR / "metadata.json").exists():
        log.error(f"  ✗ {DATA_DIR} not prepared yet.")
        log.error(f"  Run first:  python -m train.prepare_data")
        return 1

    # Load v2 metadata + stats
    with open(DATA_DIR / "metadata.json") as f:
        meta = json.load(f)
    with open(DATA_DIR / "feature_stats.json") as f:
        feature_stats = json.load(f)
    with open(DATA_DIR / "target_stats.json") as f:
        target_stats = json.load(f)

    feature_names = meta["feature_names"]
    target_names = meta["target_names"]
    log.info(f"v2 cohort: {meta['n_train']:,} train / "
             f"{meta['n_val']:,} val / {meta['n_test']:,} test")
    log.info(f"v2 features: {len(feature_names)} "
             f"({meta['n_features_v1']} v1 base + "
             f"{meta['n_features_v2_new']} v2 new)")
    log.info(f"v2 targets:  {len(target_names)}  "
             f"({len(meta['v2_new_targets'])} new heads)")
    log.info(f"  new features: {meta['v2_new_features']}")
    log.info(f"  new targets:  {meta['v2_new_targets']}")

    # Datasets + loaders (reuse v1 Dataset class)
    train_ds = NeuroDataset(
        DATA_DIR / "train.parquet", feature_names, target_names, feature_stats)
    val_ds = NeuroDataset(
        DATA_DIR / "val.parquet",   feature_names, target_names, feature_stats)
    test_ds = NeuroDataset(
        DATA_DIR / "test.parquet",  feature_names, target_names, feature_stats)
    BATCH = 256
    train_loader = DataLoader(train_ds, batch_size=BATCH, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=BATCH, shuffle=False, num_workers=0)
    test_loader = DataLoader(test_ds, batch_size=BATCH, shuffle=False, num_workers=0)

    # Model
    config = ModelConfig(
        n_features=len(feature_names),
        target_names=target_names,
        encoder_dim=256,
        encoder_depth=4,
        head_dim=64,
        dropout=0.2,
        use_missingness=True,
    )
    device = "cuda" if torch.cuda.is_available() else "cpu"
    log.info(f"Device: {device}")
    model = HemaxNeuroNet(config).to(device)
    n_params = sum(p.numel() for p in model.parameters())
    log.info(f"Model: {n_params:,} parameters")

    pos_weights = {t: target_stats[t]["pos_weight"] for t in target_names}
    log.info(f"Pos weights: {pos_weights}")
    loss_fn = MaskedMultiTaskBCELoss(target_names, pos_weights).to(device)

    optimizer = optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=30, eta_min=1e-5)

    # Train loop (calls v1 helpers)
    N_EPOCHS = 30
    PATIENCE = 5
    best_val_auc = 0.0
    best_epoch = 0
    history = []
    no_improve = 0

    log.info(f"\nTraining for up to {N_EPOCHS} epochs...")
    best_state_dict = None
    for epoch in range(1, N_EPOCHS + 1):
        tr_loss = train_one_epoch(
            model, train_loader, loss_fn, optimizer, device)
        val_loss, _val_ptl, val_metrics, *_ = evaluate(
            model, val_loader, loss_fn, device, target_names)
        scheduler.step()

        val_aucs = [m["auc"] for m in val_metrics.values()
                    if not np.isnan(m["auc"])]
        mean_auc = float(np.mean(val_aucs)) if val_aucs else 0.0

        log.info(f"Epoch {epoch:2d}/{N_EPOCHS}  "
                 f"train_loss={tr_loss:.4f}  val_loss={val_loss:.4f}  "
                 f"mean_AUC={mean_auc:.4f}")
        for t in target_names:
            m = val_metrics[t]
            tag = "★" if t in meta["v2_new_targets"] else " "
            log.info(f"           {tag} {t:<22}  "
                     f"AUC={m['auc']:.4f}  AUPRC={m['auprc']:.4f}")

        history.append({
            "epoch": epoch,
            "train_loss": tr_loss,
            "val_loss": val_loss,
            "val_metrics": val_metrics,
            "mean_auc": mean_auc,
            "lr": optimizer.param_groups[0]["lr"],
            "n_train": meta["n_train"], "n_val": meta["n_val"],
        })

        if mean_auc > best_val_auc:
            best_val_auc = mean_auc
            best_epoch = epoch
            no_improve = 0
            best_state_dict = {k: v.clone() for k, v in model.state_dict().items()}
        else:
            no_improve += 1
            if no_improve >= PATIENCE:
                log.info(f"  Early-stopping at epoch {epoch} "
                         f"(no improvement in {PATIENCE} epochs)")
                break

    # Load best and calibrate
    if best_state_dict is not None:
        model.load_state_dict(best_state_dict)
    log.info(f"\nBest epoch: {best_epoch} (mean val AUC = {best_val_auc:.4f})")

    temperatures = calibrate_temperatures(
        model, val_loader, device, target_names)
    log.info(f"Calibrated temperatures: {temperatures.tolist()}")

    if hasattr(model, "set_temperature"):
        model.set_temperature(temperatures)
        log.info("✓ Wrote calibrated temperatures back into model parameters.")
    else:
        log.warning("Model has no set_temperature(); temperatures NOT saved "
                    "with checkpoint. Inference will be uncalibrated.")

    # Final evaluation on test
    log.info("\nFinal evaluation on TEST set...")
    test_loss, _ptl, test_metrics, *_ = evaluate(
        model, test_loader, loss_fn, device, target_names)
    log.info(f"Test loss: {test_loss:.4f}")
    log.info(f"  {'Target':<24} {'AUC':>8} {'AUPRC':>8} {'Brier':>8} {'n':>6} {'n_pos':>6}")
    log.info(f"  {'-'*24} {'-'*8} {'-'*8} {'-'*8} {'-'*6} {'-'*6}")
    for t in target_names:
        m = test_metrics[t]
        tag = "★" if t in meta["v2_new_targets"] else " "
        log.info(f"  {tag}{t:<23} {m['auc']:>8.4f} {m['auprc']:>8.4f} "
                 f"{m['brier']:>8.4f} {m['n']:>6,} {m.get('n_pos', 0):>6,}")
    mean_test_auc = float(np.mean([m["auc"] for m in test_metrics.values()
                                    if not np.isnan(m["auc"])]))
    log.info(f"  {'MEAN':<24} {mean_test_auc:>8.4f}")

    save_model(
        model, OUT_DIR / "model.pt",
        feature_names=feature_names,
        target_names=target_names,
        feature_stats=feature_stats,
        test_metrics=test_metrics,
        model_version="2.0",
        history=history,
    )
    with open(OUT_DIR / "metrics.json", "w") as f:
        json.dump({
            "test_metrics": test_metrics,
            "test_loss": test_loss,
            "mean_test_auc": mean_test_auc,
            "best_epoch": best_epoch,
            "n_epochs_trained": len(history),
            "temperatures": temperatures.tolist(),
            "target_names": target_names,
            "feature_names": feature_names,
            "n_features": len(feature_names),
            "v2_new_features": meta["v2_new_features"],
            "v2_new_targets": meta["v2_new_targets"],
            "n_train": meta["n_train"],
            "n_val": meta["n_val"],
            "n_test": meta["n_test"],
        }, f, indent=2)
    with open(OUT_DIR / "history.json", "w") as f:
        json.dump(history, f, indent=2)
    log.info(f"\n✓ Saved {OUT_DIR / 'model.pt'}")
    log.info(f"✓ Saved {OUT_DIR / 'metrics.json'}")

    log.info("=" * 70)
    return 0

if __name__ == "__main__":
    sys.exit(main())
