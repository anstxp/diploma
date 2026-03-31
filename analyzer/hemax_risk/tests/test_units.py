"""Tests for `risk_api.risk.units` — lab unit normalization."""
from __future__ import annotations

import pytest

from risk_api.risk.units import normalize_lab_to_us_units, parse_lab_value

class TestParseLabValue:

    def test_int(self):
        assert parse_lab_value(42) == 42.0

    def test_float(self):
        assert parse_lab_value(3.14) == 3.14

    def test_none(self):
        assert parse_lab_value(None) is None

    def test_bool_rejected(self):
        """bool is a subclass of int, but should NOT be parsed as a value."""
        assert parse_lab_value(True) is None
        assert parse_lab_value(False) is None

    def test_pure_numeric_string(self):
        assert parse_lab_value("13.5") == 13.5

    def test_numeric_with_unit(self):
        assert parse_lab_value("8.8 mmol/L") == 8.8

    def test_comma_decimal_separator(self):
        assert parse_lab_value("5,5%") == 5.5

    def test_garbage_string(self):
        assert parse_lab_value("hello world") is None

    def test_empty_string(self):
        assert parse_lab_value("") is None

class TestGlucoseConversion:

    def test_mgdl_passthrough(self):
        assert normalize_lab_to_us_units(90, "glucose") == 90.0
        assert normalize_lab_to_us_units("90 mg/dL", "glucose") == 90.0

    def test_mmol_to_mgdl_explicit(self):
        # 5.0 × 18.0182 ≈ 90.1
        result = normalize_lab_to_us_units("5.0 mmol/L", "glucose")
        assert 89.0 < result < 91.0

    def test_heuristic_low_values_string_treated_as_mmol(self):
        """A string '5.0' with no unit for glucose is heuristically interpreted
        as mmol/L (unrealistic in mg/dL). Numeric inputs pass through."""
        result = normalize_lab_to_us_units("5.0", "glucose")
        assert 89.0 < result < 91.0  # converted

    def test_numeric_input_no_heuristic(self):
        """Numeric input is taken at face value — heuristics apply to strings only."""
        assert normalize_lab_to_us_units(5.0, "glucose") == 5.0

    def test_heuristic_high_values_kept_as_mgdl(self):
        """A bare 90 (no unit) is realistic mg/dL."""
        assert normalize_lab_to_us_units(90, "glucose") == 90.0

class TestCholesterolConversion:

    def test_mgdl_passthrough(self):
        assert normalize_lab_to_us_units(200, "tchol") == 200.0

    def test_mmol_to_mgdl(self):
        # 5.0 × 38.67 ≈ 193.4
        result = normalize_lab_to_us_units("5.0 mmol/L", "tchol")
        assert 192.0 < result < 195.0

    def test_hdl_same_factor(self):
        result = normalize_lab_to_us_units("1.5 mmol/L", "hdl")
        # 1.5 × 38.67 ≈ 58
        assert 57.0 < result < 59.0

    def test_ldl_same_factor(self):
        result = normalize_lab_to_us_units("3.0 mmol/L", "ldl")
        # 3.0 × 38.67 ≈ 116
        assert 115.0 < result < 117.0

class TestTriglyceridesConversion:

    def test_mmol_to_mgdl(self):
        # 2.0 × 88.57 ≈ 177
        result = normalize_lab_to_us_units("2.0 mmol/L", "trigly")
        assert 176.0 < result < 178.0

class TestCreatinineConversion:

    def test_mgdl_passthrough(self):
        assert normalize_lab_to_us_units(1.0, "creatinine") == 1.0

    def test_umol_to_mgdl(self):
        # 88 µmol/L ÷ 88.4 ≈ 1.0
        result = normalize_lab_to_us_units("88 µmol/L", "creatinine")
        assert 0.99 < result < 1.01

    def test_heuristic_string_large_values_treated_as_umol(self):
        """A string '88' for creatinine is unrealistic in mg/dL — converted as µmol/L."""
        result = normalize_lab_to_us_units("88", "creatinine")
        assert 0.99 < result < 1.01

class TestUreaVsBun:
    """Regression: urea and BUN use different factors. Don't confuse them."""

    def test_urea_factor(self):
        # 7 mmol/L × 6.0 ≈ 42 mg/dL (urea molecule)
        result = normalize_lab_to_us_units("7 mmol/L", "urea")
        assert 41.0 < result < 43.0

    def test_bun_factor(self):
        # 7 mmol/L × 2.8 ≈ 19.6 mg/dL (BUN — nitrogen mass only)
        result = normalize_lab_to_us_units("7 mmol/L", "bun")
        assert 18.0 < result < 21.0

class TestBilirubinConversion:

    def test_umol_to_mgdl(self):
        # 17 µmol/L ÷ 17.1 ≈ 1.0
        result = normalize_lab_to_us_units("17 µmol/L", "bilirubin")
        assert 0.95 < result < 1.05

class TestHemoglobinConversion:

    def test_gdl_passthrough(self):
        assert normalize_lab_to_us_units(14.5, "hgb") == 14.5

    def test_gl_to_gdl(self):
        # 145 g/L → 14.5 g/dL
        result = normalize_lab_to_us_units("145 g/L", "hgb")
        assert result == 14.5

    def test_heuristic_string_high_values_treated_as_gl(self):
        # String '145' with no unit — heuristically g/L
        assert normalize_lab_to_us_units("145", "hgb") == 14.5

class TestHbA1cConversion:

    def test_no_conversion(self):
        # A1c stays as %
        assert normalize_lab_to_us_units(6.5, "hba1c") == 6.5

    def test_string_with_percent(self):
        assert normalize_lab_to_us_units("6.5%", "hba1c") == 6.5

class TestCRPConversion:

    def test_mgl_passthrough(self):
        # CRP is already mg/L
        assert normalize_lab_to_us_units(5.0, "crp") == 5.0

class TestElectrolytes:

    @pytest.mark.parametrize("name", ["sodium", "potassium", "chloride", "bicarbonate"])
    def test_mmol_passthrough(self, name):
        # These are already mmol/L in both unit systems
        assert normalize_lab_to_us_units(140, name) == 140.0

class TestEdgeCases:

    def test_none_input(self):
        assert normalize_lab_to_us_units(None, "glucose") is None

    def test_bool_input(self):
        assert normalize_lab_to_us_units(True, "glucose") is None

    def test_garbage_string(self):
        assert normalize_lab_to_us_units("not a number", "glucose") is None

    def test_unknown_lab_passes_through(self):
        assert normalize_lab_to_us_units(42, "unknown_xyz") == 42.0
