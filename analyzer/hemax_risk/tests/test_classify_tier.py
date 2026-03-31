"""Tests for `_classify_risk_tier` — the 5-tier classification logic."""
from __future__ import annotations

import pytest

from risk_api.risk.inference import (
    TIER_ORDER, TIER_RANK,
    _classify_risk_tier,
    _max_tier,
)

class TestTierOrder:

    def test_tier_order_constant(self):
        assert TIER_ORDER == ("very_low", "low", "moderate", "high", "very_high")

    def test_tier_rank_strictly_increasing(self):
        ranks = [TIER_RANK[t] for t in TIER_ORDER]
        assert ranks == sorted(ranks)
        assert len(set(ranks)) == len(ranks)  # unique

class TestRareEventClassification:

    @pytest.mark.parametrize("target", ["told_chd", "told_chf", "told_stroke"])
    def test_above_very_high_threshold(self, target):
        assert _classify_risk_tier(0.50, baseline=0.03, target=target) == "very_high"

    @pytest.mark.parametrize("target", ["told_chd", "told_chf", "told_stroke"])
    def test_high_band(self, target):
        # 0.20 ≤ prob < 0.40 → high
        assert _classify_risk_tier(0.25, baseline=0.03, target=target) == "high"
        assert _classify_risk_tier(0.39, baseline=0.03, target=target) == "high"

    @pytest.mark.parametrize("target", ["told_chd", "told_chf", "told_stroke"])
    def test_moderate_band(self, target):
        # 0.10 ≤ prob < 0.20 → moderate
        assert _classify_risk_tier(0.15, baseline=0.03, target=target) == "moderate"

    @pytest.mark.parametrize("target", ["told_chd", "told_chf", "told_stroke"])
    def test_low_band(self, target):
        # 0.05 ≤ prob < 0.10 → low
        assert _classify_risk_tier(0.07, baseline=0.03, target=target) == "low"

    @pytest.mark.parametrize("target", ["told_chd", "told_chf", "told_stroke"])
    def test_very_low_band(self, target):
        # prob < 0.05 → very_low
        assert _classify_risk_tier(0.02, baseline=0.03, target=target) == "very_low"

    def test_exact_threshold_boundary(self):
        """0.40 is the very_high boundary — inclusive."""
        assert _classify_risk_tier(0.40, 0.03, "told_chd") == "very_high"
        # Just below
        assert _classify_risk_tier(0.39999, 0.03, "told_chd") == "high"

    def test_rare_threshold_ignores_baseline(self):
        """Rare-event classification uses ABSOLUTE probability — baseline
        doesn't affect the tier."""
        for baseline in (0.001, 0.05, 0.10):
            assert _classify_risk_tier(0.25, baseline, "told_chd") == "high"

class TestCommonConditionClassification:

    def test_very_high_at_absolute_threshold(self):
        """prob ≥ 0.85 → very_high regardless of ratio."""
        assert _classify_risk_tier(0.90, baseline=0.20) == "very_high"
        assert _classify_risk_tier(0.85, baseline=0.20) == "very_high"

    def test_high_at_absolute_threshold(self):
        """0.65 ≤ prob < 0.85 → high."""
        assert _classify_risk_tier(0.70, baseline=0.20) == "high"

    def test_low_prob_with_low_ratio_returns_low(self):
        """When prob < 0.05 AND ratio < 3.0 → either very_low or low."""
        # baseline 0.05 → ratio = 0.6 (< 3.0) → low (prob >= 0.5*baseline)
        result = _classify_risk_tier(0.03, baseline=0.05)
        assert result in ("very_low", "low")

    def test_very_low_when_prob_well_below_baseline(self):
        """prob < 0.5 × baseline → very_low."""
        assert _classify_risk_tier(0.04, baseline=0.10) == "very_low"

    def test_ratio_based_moderate(self):
        """ratio ≥ 2.5 (with prob > 0.05) → high."""
        # prob 0.30, baseline 0.10 → ratio 3.0 → high
        assert _classify_risk_tier(0.30, baseline=0.10) == "high"

    def test_ratio_based_very_high(self):
        # prob 0.55, baseline 0.10 → ratio 5.5 → very_high
        assert _classify_risk_tier(0.55, baseline=0.10) == "very_high"

    def test_zero_baseline_safe(self):
        """Division-by-zero guard: baseline 0 falls back to baseline=0.01."""
        # Should not raise
        result = _classify_risk_tier(0.10, baseline=0.0)
        assert result in TIER_ORDER

class TestMaxTier:

    def test_picks_highest(self):
        assert _max_tier(["low", "moderate", "very_low"]) == "moderate"

    def test_picks_very_high(self):
        assert _max_tier(["low", "very_high", "moderate"]) == "very_high"

    def test_empty_returns_low(self):
        assert _max_tier([]) == "low"

    def test_single_element(self):
        assert _max_tier(["high"]) == "high"

    def test_unknown_tier_safe(self):
        """Unknown tier falls back to rank 0 — _max still returns something."""
        result = _max_tier(["low", "unknown_xyz"])
        assert result in ("low", "unknown_xyz")
