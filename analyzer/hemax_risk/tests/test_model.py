"""Tests for the loaded PyTorch model (architecture + saved artifacts)."""
from __future__ import annotations

from pathlib import Path

import pytest

class TestModelLoading:

    def test_predictor_loads(self, predictor):
        """RiskPredictor instantiates successfully from saved weights."""
        assert predictor is not None
        assert predictor.model is not None

    def test_targets_count(self, predictor):
        """The model predicts exactly 6 targets."""
        assert len(predictor.target_names) == 6

    def test_target_names(self, predictor):
        """Target names match the trained set."""
        assert set(predictor.target_names) == {
            "told_htn", "told_diabetes", "told_high_chol",
            "told_chd", "told_chf", "told_stroke",
        }

    def test_feature_count(self, predictor):
        """The model takes 46 features."""
        assert len(predictor.feature_names) == 46

    def test_feature_stats_present(self, predictor):
        """Each feature must have a mean + std."""
        for fname in predictor.feature_names:
            assert fname in predictor.feature_stats
            stats = predictor.feature_stats[fname]
            assert "mean" in stats
            assert "std" in stats

    def test_target_stats_present(self, predictor):
        """Each target must have a population prevalence."""
        for tname in predictor.target_names:
            assert tname in predictor.target_stats
            assert "prevalence" in predictor.target_stats[tname]

    def test_means_array_shape(self, predictor):
        """means and stds arrays match feature_names length."""
        n = len(predictor.feature_names)
        assert predictor.means.shape == (n,)
        assert predictor.stds.shape == (n,)

    def test_isotonic_params_loaded(self, predictor):
        """Isotonic calibration params are loaded for all 6 targets."""
        assert predictor.isotonic_params is not None
        for target in predictor.target_names:
            assert target in predictor.isotonic_params, (
                f"Isotonic params missing for {target}"
            )

    def test_isotonic_params_structure(self, predictor):
        """Each isotonic block has x_thresholds + y_thresholds arrays."""
        for target, params in predictor.isotonic_params.items():
            assert "x_thresholds" in params
            assert "y_thresholds" in params
            assert len(params["x_thresholds"]) == len(params["y_thresholds"])

    def test_isotonic_y_is_monotone(self, predictor):
        """y_thresholds must be non-decreasing (isotonic regression)."""
        for target, params in predictor.isotonic_params.items():
            ys = params["y_thresholds"]
            for i in range(1, len(ys)):
                assert ys[i] >= ys[i-1] - 1e-9, (
                    f"{target}: y not monotone at index {i}"
                )

class TestModelArchitecture:

    def test_model_in_eval_mode(self, predictor):
        """Predictor sets eval mode after loading."""
        assert not predictor.model.training

    def test_model_runs_on_cpu(self, predictor):
        """Default device is CPU."""
        assert predictor.device == "cpu"

    def test_model_version_accessible(self, predictor):
        """model_version is read via .get() with default — may be absent in
        old checkpoints. Just verify the call doesn't raise."""
        version = predictor.extras.get("model_version", "unknown")
        assert version is None or isinstance(version, str)
