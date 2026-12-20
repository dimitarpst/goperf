import numpy as np
import pytest

from goperf.compare import cliffs_delta, compare_values, effect_label, smallest_p_value


def test_cliffs_delta_extremes():
    a = np.array([1.0, 2.0, 3.0])
    assert cliffs_delta(a, a + 10) == 1.0
    assert cliffs_delta(a, a - 10) == -1.0
    assert cliffs_delta(a, a) == 0.0


def test_effect_labels():
    assert effect_label(0.1) == "negligible"
    assert effect_label(-0.2) == "small"
    assert effect_label(0.4) == "medium"
    assert effect_label(-1.0) == "large"


def test_smallest_p_value():
    assert smallest_p_value(3, 3) == pytest.approx(0.1)
    assert smallest_p_value(4, 4) == pytest.approx(2 / 70)
    assert smallest_p_value(5, 5) == pytest.approx(2 / 252)


def test_clear_fps_drop_is_a_regression():
    baseline = [120.1, 119.8, 120.5, 120.3, 119.9]
    candidate = [110.2, 110.9, 110.4, 109.8, 110.6]
    result = compare_values(baseline, candidate)
    assert result.verdict == "regression"
    assert result.change_pct == pytest.approx(-8.1, abs=0.1)
    assert result.ci_high_pct < 0
    assert result.cliffs_delta == -1.0
    assert result.summary.startswith("Candidate is slower")


def test_higher_frame_time_is_a_regression():
    baseline = [8.0, 8.1, 8.0, 7.9, 8.1]
    candidate = [9.0, 9.1, 8.9, 9.0, 9.2]
    assert compare_values(baseline, candidate, metric="p99_ms").verdict == "regression"
    assert compare_values(candidate, baseline, metric="p99_ms").verdict == "improvement"


def test_small_change_is_no_change_even_if_consistent():
    baseline = [100.0, 100.1, 100.2, 99.9, 100.0]
    candidate = [99.0, 99.1, 99.2, 98.9, 99.0]
    assert compare_values(baseline, candidate).verdict == "no_change"


def test_three_runs_cannot_be_significant():
    result = compare_values([120.0, 121.0, 120.5], [100.0, 101.0, 100.5])
    assert result.verdict == "inconclusive"
    assert any("smallest possible p-value is 0.10" in w for w in result.warnings)


def test_unknown_metric_is_rejected():
    with pytest.raises(ValueError):
        compare_values([1.0, 2.0], [1.0, 2.0], metric="fps")
