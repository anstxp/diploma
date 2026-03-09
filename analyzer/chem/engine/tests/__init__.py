"""
chem_api tests
===============

Full test suite organized by concern:

  test_units.py         — unit-conversion helpers (17 functions)
  test_parse.py         — alternative parser (parse_number_and_unit)
  test_config.py        — ChemConfig + SeverityBand
  test_knowledge.py     — LABS catalog (34 analytes)
  test_derived.py       — eGFR, anion gap, non-HDL, TC/HDL, TG/HDL, etc.
  test_rules.py         — every clinical signal (39 total)
  test_analyze.py       — full pipeline: aliases, derivation, sorting,
                          determinism (100×), edge cases
  test_narrative.py     — narrative engine: clusters, templates, parity
  test_api.py           — FastAPI endpoints (6 paths)
  test_e2e.py           — 21 curated clinical scenarios
  test_requirements.py  — : each maps to one project
                          requirement (R1-R9), used at diploma report validation

Run from `engine/`:

    pytest tests/ -v
"""
