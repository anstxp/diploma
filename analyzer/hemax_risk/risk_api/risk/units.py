"""
units.py — shared lab-value unit normalization.

Both the predictor (inference.py) and the narrative engine need to convert
lab values from possibly-string SI inputs (e.g. "8.8 mmol/L") to the US-unit
numeric form the model was trained on. Previously this logic only existed
in narrative_engine.py — predictor silently dropped any non-numeric value
via `float(value)` → ValueError, so a payload like

    {"labs": {"glucose": "8.8 mmol/L"}}

was invisible to the model while still being rendered in the narrative
text. That asymmetry produced reports describing labs the model never saw.

This module is the single source of truth. inference.py imports
`normalize_lab_to_us_units` and `parse_lab_value`; narrative_engine.py
keeps its existing function name as a thin wrapper for backward compat.

Canonical conversion factors:
    glucose:       mmol/L × 18.0182  = mg/dL
    cholesterol:   mmol/L × 38.6700  = mg/dL  (TC, HDL, LDL)
    triglycerides: mmol/L × 88.5700  = mg/dL
    creatinine:    µmol/L ÷ 88.4017  = mg/dL
    urea/BUN:      mmol/L × 6.0 (urea) / × 2.8 (BUN) → mg/dL
    bilirubin:     µmol/L ÷ 17.1     = mg/dL
    calcium:       mmol/L × 4.008    = mg/dL
    hba1c:         no conversion (%-DCCT)
    crp:           mg/L direct (no SI/US split)
"""
from __future__ import annotations

import re
from typing import Optional, Union

_NUM_RE = re.compile(r"^[-+]?(\d+(?:[.,]\d+)?)")

def parse_lab_value(value) -> Optional[float]:
    """Return the leading numeric part of a value, or None if unparseable.

    Accepts int/float pass-through, parses strings like "8.8 mmol/L",
    "120 mg/dL", "5,5%", "13.5". Leaves unit suffix detection to
    `normalize_lab_to_us_units` which knows the target unit.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str):
        return None
    s = value.strip()
    m = _NUM_RE.match(s)
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", "."))
    except ValueError:
        return None

def normalize_lab_to_us_units(value, lab_name: str) -> Optional[float]:
    """Convert a lab value (int, float, or string with units) to the US
    numeric form the RISK model expects.

    Returns None if the value can't be parsed. The model treats None as
    a missing feature (the missingness mask then signals that to the NN).
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str):
        return None

    s = value.strip().lower()
    num = parse_lab_value(s)
    if num is None:
        return None

    has_mmol = "mmol" in s
    has_umol = "µmol" in s or "umol" in s or "мкмоль" in s
    has_mgdl = "mg/dl" in s or "мг/дл" in s
    has_gl   = (" g/l" in s or s.endswith("g/l")
                or " г/л" in s or s.endswith("г/л"))

    name = lab_name.lower()

    # Glucose: mmol/L → mg/dL
    if name in ("glucose", "glucose_fasting", "fasting_glucose"):
        if has_mmol:
            return round(num * 18.0182, 1)
        if has_mgdl:
            return num
        return round(num * 18.0182, 1) if num <= 25 else num

    # Cholesterol family
    if name in ("tchol", "total_cholesterol", "hdl", "ldl"):
        if has_mmol:
            return round(num * 38.67, 1)
        if has_mgdl:
            return num
        return round(num * 38.67, 1) if num <= 15 else num
    if name in ("trigly", "triglycerides"):
        if has_mmol:
            return round(num * 88.57, 1)
        if has_mgdl:
            return num
        return round(num * 88.57, 1) if num <= 15 else num

    # Creatinine
    if name in ("creatinine",):
        if has_umol:
            return round(num / 88.4017, 2)
        if has_mgdl:
            return num
        # ≤10 mg/dL likely, >10 likely µmol/L
        return num if num <= 10 else round(num / 88.4017, 2)

    if name in ("urea",):
        if has_mmol:
            return round(num * 6.0, 1)
        return num  # assume mg/dL
    if name in ("bun", "bun_mgdl"):
        if has_mmol:
            return round(num * 2.8, 1)
        return num  # assume mg/dL

    # Bilirubin
    if name in ("bilirubin", "bilirubin_total"):
        if has_umol:
            return round(num / 17.1, 2)
        return num

    # Hemoglobin: g/L → g/dL is just ÷10
    if name in ("hb_gdl", "hgb", "hemoglobin", "hb"):
        if has_gl:
            return round(num / 10.0, 1)
        # Heuristic: ≥40 almost certainly g/L (g/dL max ~24)
        return round(num / 10.0, 1) if num >= 40 else num

    # HbA1c: no conversion, just strip "%"
    if name in ("hba1c", "a1c", "hba1c_pct"):
        return num

    # CRP: mg/L is already the US convention (no split)
    if name in ("crp", "hs_crp"):
        return num

    if name in ("sodium", "potassium", "chloride", "bicarbonate",
                "sodium_mmoll", "potassium_mmoll", "chloride_mmoll",
                "bicarbonate_mmoll"):
        return num

    return num
