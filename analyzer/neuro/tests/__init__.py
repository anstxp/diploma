"""
neuro tests
=====================

Full test suite for the NEURO ML module (multi-task NN trained on NHANES
mental-health + sleep targets).

  test_units.py            — lab unit normalization
  test_aliases.py          — input field aliases
  test_classify_tier.py    — _classify_risk_tier boundary logic
  test_aggregate_tier.py   — _aggregate_overall_tier safety rule
  test_model.py            — model loads, has correct architecture, 7 targets
  test_inference.py        — full pipeline: payload → prediction; determinism,
                              sex normalization, missing values, dropped keys
  test_calibration.py      — isotonic recalibration is applied + correct
  test_narrative.py        — 13 clusters × 2 templates
  test_api.py              — FastAPI endpoints (/healthz, /info, /analyze, …)
  test_e2e.py              — 12 clinical scenarios (incl. SAFETY scenarios)
  test_requirements.py     —  (R1-R9)

Run from `neuro/`:

    pytest tests/ -v
"""
