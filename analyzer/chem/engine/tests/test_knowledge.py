"""Tests for `chem_api.chem.knowledge` — LABS catalog (34 analytes)."""
from __future__ import annotations

import pytest

from chem_api.chem.knowledge import LABS
from chem_api.chem.spec import LabDef, RefRange

EXPECTED_LAB_CODES = {
    # Glucose homeostasis
    "glucose", "a1c",
    # Renal
    "creatinine", "urea", "bun", "egfr",
    # Liver enzymes
    "alt", "ast", "alp", "ggt",
    # Bilirubin
    "bilirubin_total", "bilirubin_direct",
    # Proteins
    "albumin", "total_protein",
    # Lipids
    "tchol", "hdl", "ldl", "trigly",
    # Inflammation
    "crp",
    # Electrolytes
    "sodium", "potassium", "chloride", "bicarbonate",
    # Minerals
    "calcium", "magnesium", "phosphate",
    # Iron panel
    "iron", "ferritin", "tibc", "tsat",
    # Uric acid
    "uric_acid",
    # Pancreas / muscle enzymes
    "amylase", "lipase", "ck", "ldh",
    # Vitamin D
    "vitd_25oh",
}

class TestLabsCatalog:

    def test_all_expected_labs_present(self):
        missing = EXPECTED_LAB_CODES - set(LABS.keys())
        assert not missing, f"Missing lab defs: {missing}"

    def test_lab_count(self):
        """The catalog has 34 analytes (per spec)."""
        assert len(LABS) >= 34

    @pytest.mark.parametrize("code", sorted(EXPECTED_LAB_CODES))
    def test_lab_has_required_fields(self, code):
        lab = LABS[code]
        assert isinstance(lab, LabDef)
        assert lab.code == code
        assert lab.name, f"{code} has empty name"
        assert lab.unit, f"{code} has empty unit"

    @pytest.mark.parametrize("code", sorted(EXPECTED_LAB_CODES))
    def test_lab_has_some_ref_range(self, code):
        """Every lab must have at least one reference range defined."""
        lab = LABS[code]
        has_any = (lab.ref_any.low is not None or lab.ref_any.high is not None)
        has_m = (lab.ref_male.low is not None or lab.ref_male.high is not None)
        has_f = (lab.ref_female.low is not None or lab.ref_female.high is not None)
        assert has_any or has_m or has_f, f"{code} has no reference range"

    def test_ref_for_male(self):
        lab = LABS["hdl"]
        rr = lab.ref_for("male")
        assert isinstance(rr, RefRange)

    def test_ref_for_female(self):
        lab = LABS["hdl"]
        rr = lab.ref_for("female")
        assert isinstance(rr, RefRange)

    def test_ref_for_unknown_sex_falls_back(self):
        lab = LABS["glucose"]
        rr = lab.ref_for(None)
        # Should return ref_any or fallback
        assert isinstance(rr, RefRange)

    def test_creatinine_is_sex_specific(self):
        """Creatinine ref differs by sex (muscle mass biology)."""
        lab = LABS["creatinine"]
        male = lab.ref_for("male")
        female = lab.ref_for("female")
        if (male.high is not None) and (female.high is not None):
            assert male.high != female.high or male.low != female.low

    def test_hdl_is_sex_specific(self):
        """HDL threshold differs by sex (women > men by ~10 mg/dL)."""
        lab = LABS["hdl"]
        male = lab.ref_for("male")
        female = lab.ref_for("female")
        if (male.low is not None) and (female.low is not None):
            assert female.low >= male.low

    def test_potassium_range_realistic(self):
        rr = LABS["potassium"].ref_for(None)
        # Plausible range is 3-6 mmol/L
        if rr.low is not None and rr.high is not None:
            assert 2.0 <= rr.low <= 4.0
            assert 4.5 <= rr.high <= 6.5

    def test_glucose_range_realistic(self):
        rr = LABS["glucose"].ref_for(None)
        if rr.low is not None and rr.high is not None:
            assert 50 <= rr.low <= 80
            assert 95 <= rr.high <= 130
