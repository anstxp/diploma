"""
cbc_api tests
==============

The full test suite is organised by concern:

  test_units.py         — unit-conversion helpers and string parsing
  test_config.py        — CBCConfig dataclass + config-override loading
  test_knowledge.py     — LABS catalog integrity + reference ranges
  test_pediatric.py     — age-banded pediatric reference ranges
  test_validation.py    — physiological plausibility, unit confusion,
                          fraction-vs-percent auto-detection
  test_rules.py         — every clinical signal: one test per rule
  test_analyze.py       — full pipeline: alias resolution, abs-count
                          derivation, sort order, determinism
  test_narrative.py     — narrative engine: clusters, templates, parity
  test_api.py           — FastAPI endpoints (httpx TestClient)
  test_e2e.py           — 14 curated clinical scenarios
  test_requirements.py  — : each test maps to one explicit
                          requirement of the project, used to demonstrate
                          conformance during the diploma report validation

Run the whole suite from `engine/`:

    pytest tests/ -v
"""
