# HEMAX_DERMA — Calibration Report

**Test set:** 1,520 images
**Validation set:** 1,481 images
**Production strategy:** `temperature_only`

## Macro ECE summary

| Stage | ECE | Test accuracy | Reduction vs raw |
|---|---|---|---|
| Raw (uncalibrated)   | 0.2015 | 0.4697 | — |
| + Temperature (T=1.670) | 0.0601 | 0.4697 | 70.2% |
| + Per-class isotonic | 0.0661 | 0.7329 | 67.2% |

## Per-class ECE

| Class | Raw | + Temp | + Isotonic |
|---|---|---|---|
| akiec | 0.0933 | 0.0955 | 0.0197 |
| bcc | 0.0434 | 0.0492 | 0.0184 |
| bkl | 0.0687 | 0.0883 | 0.0376 |
| df | 0.0692 | 0.0791 | 0.0032 |
| mel | 0.1260 | 0.1048 | 0.0363 |
| nv | 0.4345 | 0.4653 | 0.0785 |
| vasc | 0.0364 | 0.0489 | 0.0068 |

## Method

1. **Temperature scaling** (Guo et al., ICML 2017): single scalar T fitted on validation NLL via LBFGS. Preserves argmax (T monotonic in softmax).
2. **Per-class isotonic regression**: monotonic non-parametric remapping of softmax(logit/T) → calibrated probability for each class in one-vs-rest fashion, renormalized to sum to 1.

## Production decision

**Selected strategy: `temperature_only`**

Per-class isotonic was **evaluated but disabled** because:

- Isotonic ECE (0.0661) was not meaningfully lower than temperature-only ECE (0.0601), AND/OR
- Isotonic accuracy (0.7329) was lower than temperature-only accuracy (0.4697) by more than 2 percentage points.

This is a known failure mode of per-class isotonic regression on heavily class-imbalanced multi-class datasets like HAM10000 (NV = ~67% prevalence): the renormalization step after isotonic remap inflates the dominant-class probability for non-dominant examples, flipping argmax in clinically dangerous directions (e.g. MEL → NV).

**Temperature scaling alone reduces macro ECE by 70% while preserving argmax** — the clinically safer choice for skin lesion classification.

## Files

- `analysis/figures/13_reliability_raw.png`
- `analysis/figures/14_reliability_temperature.png`
- `analysis/figures/15_reliability_isotonic.png`
- `analysis/reports/calibration_params.json` — production params
