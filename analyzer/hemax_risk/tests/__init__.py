"""
risk_api tests
===============

Full test suite for the HEMAX_RISK ML module. Unlike CBC/CHEM (rule-based),
this engine is a PyTorch neural network. The test strategy reflects that:

  test_units.py            — lab unit normalization (independent of model)
  test_aliases.py          — input field aliases
  test_classify_tier.py    — _classify_risk_tier boundary logic
  test_aggregate_tier.py   — _aggregate_overall_tier rules
  test_model.py            — model loads, has correct architecture, returns
                              6 calibrated probabilities
  test_inference.py        — full pipeline: payload → prediction; determinism,
                              sex normalization, missing values, dropped keys
  test_calibration.py      — isotonic recalibration is applied + correct
  test_narrative.py        — 17 clusters × 2 templates
  test_api.py              — FastAPI endpoints (/healthz, /info, /analyze, …)
  test_e2e.py              — 12 clinical scenarios
  test_requirements.py     —  (R1-R9)

Run from `hemax_risk/`:

    pytest tests/ -v
"""
