"""
units.py — shared lab-value unit normalization.

NEURO has the same asymmetry RISK used to have: the predictor silently
dropped any non-numeric value via `float(value)` → ValueError, so a payload
like `{"labs": {"glucose": "8.8 mmol/L"}}` was invisible to the model.
The downstream narrative engine, however, was perfectly happy with such
inputs — leading to reports that referenced labs the neural network
never actually saw.

This module is the single source of truth for unit normalization within
NEURO. Mirrors `risk_api/risk/units.py` deliberately so the two services
behave identically on equivalent inputs.

Canonical conversion factors:
    glucose:       mmol/L × 18.0182  = mg/dL
    cholesterol:   mmol/L × 38.6700  = mg/dL  (TC, HDL, LDL)
    triglycerides: mmol/L × 88.5700  = mg/dL
    creatinine:    µmol/L ÷ 88.4017  = mg/dL
    urea/BUN:      mmol/L × 6.0 (urea) / × 2.8 (BUN) → mg/dL
    bilirubin:     µmol/L ÷ 17.1     = mg/dL
    hemoglobin:    g/L ÷ 10          = g/dL
    hba1c:         no conversion (%-DCCT)
    crp:           mg/L direct (no SI/US split)
"""
from __future__ import annotations

import re
from typing import Optional

_NUM_RE = re.compile(r"^[-+]?(\d+(?:[.,]\d+)?)")

def parse_lab_value(value) -> Optional[float]:
    """Return the leading numeric part of a value, or None if unparseable."""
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
    numeric form the NEURO model expects. Returns None when unparseable;
    the predictor treats None as missing and uses the missingness mask.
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
        # Heuristic: ≤25 almost certainly mmol/L
        return round(num * 18.0182, 1) if num <= 25 else num

    # Cholesterol family
    if name in ("tchol", "tchol_mgdl", "total_cholesterol", "hdl", "hdl_mgdl",
                "ldl", "ldl_mgdl"):
        if has_mmol:
            return round(num * 38.67, 1)
        if has_mgdl:
            return num
        return round(num * 38.67, 1) if num <= 15 else num
    if name in ("trigly", "trigly_mgdl", "triglycerides"):
        if has_mmol:
            return round(num * 88.57, 1)
        if has_mgdl:
            return num
        return round(num * 88.57, 1) if num <= 15 else num

    # non-HDL: same factor as TC (it's just TC - HDL after conversion)
    if name in ("non_hdl_mgdl", "non_hdl"):
        if has_mmol:
            return round(num * 38.67, 1)
        return num

    # Creatinine
    if name in ("creatinine", "creatinine_mgdl"):
        if has_umol:
            return round(num / 88.4017, 2)
        if has_mgdl:
            return num
        return num if num <= 10 else round(num / 88.4017, 2)

    # Urea / BUN — different MWs (urea ×6.0, BUN ×2.8 from mmol/L)
    if name in ("urea",):
        if has_mmol:
            return round(num * 6.0, 1)
        return num
    if name in ("bun", "bun_mgdl"):
        if has_mmol:
            return round(num * 2.8, 1)
        return num

    # Bilirubin
    if name in ("bilirubin", "bilirubin_total"):
        if has_umol:
            return round(num / 17.1, 2)
        return num

    # Uric acid
    if name in ("uric_acid", "uric_acid_mgdl"):
        # µmol/L → mg/dL is ÷59.48
        if has_umol:
            return round(num / 59.48, 2)
        return num

    # Hemoglobin: g/L → g/dL
    if name in ("hb_gdl", "hgb", "hemoglobin", "hb"):
        if has_gl:
            return round(num / 10.0, 1)
        return round(num / 10.0, 1) if num >= 40 else num

    if name in ("iron_chem_ugdl", "iron", "serum_iron"):
        if has_umol:
            return round(num * 5.587, 1)
        return num

    # Albumin: g/L → g/dL
    if name in ("albumin_gdl", "albumin"):
        if has_gl:
            return round(num / 10.0, 1)
        return round(num / 10.0, 1) if num >= 25 else num

    # Globulin: same g/L → g/dL convention
    if name in ("globulin_gdl", "globulin"):
        if has_gl:
            return round(num / 10.0, 1)
        return round(num / 10.0, 1) if num >= 15 else num

    # Total protein: g/L → g/dL
    if name in ("protein_total_gdl", "total_protein", "protein_total"):
        if has_gl:
            return round(num / 10.0, 1)
        return round(num / 10.0, 1) if num >= 40 else num

    # Calcium, phosphorus: mg/dL canonical; mmol/L convertible
    if name in ("calcium_mgdl", "calcium"):
        if has_mmol:
            return round(num * 4.008, 1)
        return num
    if name in ("phosphorus_mgdl", "phosphorus", "phosphate"):
        if has_mmol:
            return round(num * 3.097, 1)
        return num

    # HbA1c: no conversion, strip "%"
    if name in ("hba1c", "a1c", "hba1c_pct"):
        return num

    # CRP / hs-CRP: mg/L is canonical (no SI/US split)
    if name in ("crp", "hs_crp"):
        return num

    # Ferritin: ng/mL = µg/L (1:1, no conversion needed)
    if name in ("ferritin", "ferritin_ngml"):
        return num

    # Vitamin D: ng/mL canonical; nmol/L ÷ 2.496
    if name in ("vit_d", "vit_d_total", "vitamin_d", "vitd_25oh"):
        if "nmol" in s:
            return round(num / 2.496, 1)
        return num

    # Sodium, potassium, chloride, bicarbonate — mmol/L is standard
    if name in ("sodium", "sodium_mmoll", "potassium", "potassium_mmoll",
                "chloride", "chloride_mmoll", "bicarbonate", "bicarbonate_mmoll"):
        return num

    # Default: pass through. Better than dropping it.
    return num
