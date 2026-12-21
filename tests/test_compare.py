import numpy as np
import pytest

from goperf.compare import (
    cliffs_delta,
    compare_values,
    effect_label,
    recording_order,
    run_order_shift,
    smallest_p_value,
)
from goperf.metrics import RunMetrics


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


def test_steady_drift_is_measured_exactly():
    # Every run is 1 FPS slower than the one before; the candidate itself changes nothing.
    baseline = [100.0, 99.0, 98.0, 97.0, 96.0]
    candidate = [95.0, 94.0, 93.0, 92.0, 91.0]
    assert run_order_shift(np.array(baseline), np.array(candidate), "AAAAABBBBB") == -5.0
    # Alternating, the candidate runs are only one position later on average.
    a = np.array([100.0, 98.0, 96.0, 94.0, 92.0])
    b = np.array([99.0, 97.0, 95.0, 93.0, 91.0])
    assert run_order_shift(a, b, "ABABABABAB") == pytest.approx(-1.0)


def test_a_real_difference_is_not_drift():
    a = np.array([100.0, 100.0, 100.0])
    b = np.array([90.0, 90.0, 90.0])
    assert run_order_shift(a, b, "AAABBB") == 0.0


def test_order_must_match_the_runs():
    a, b = np.array([1.0, 2.0]), np.array([1.0, 2.0])
    for order in ("AAB", "AABBB", "AXBB"):
        with pytest.raises(ValueError):
            run_order_shift(a, b, order)


def test_drift_alone_is_inconclusive_when_order_is_known():
    baseline = [100.0, 99.0, 98.0, 97.0, 96.0]
    candidate = [95.0, 94.0, 93.0, 92.0, 91.0]
    assert compare_values(baseline, candidate).verdict == "regression"

    assert compare_values(baseline, candidate, order="").order is None
    result = compare_values(baseline, candidate, order="aaaaabbbbb")
    assert result.verdict == "inconclusive"
    assert result.order == "AAAAABBBBB"
    assert result.order_shift_pct == pytest.approx(-5.1, abs=0.1)
    assert "drift" in result.summary
    assert any(w.startswith("run order can explain this") for w in result.warnings)


def test_drift_can_hide_a_real_slowdown():
    # Runs get 1 FPS faster each time, and the candidate is 6% slower.
    baseline = [100.0, 101.0, 102.0, 103.0, 104.0]
    candidate = [0.94 * x for x in (105.0, 106.0, 107.0, 108.0, 109.0)]
    result = compare_values(baseline, candidate, order="AAAAABBBBB")
    assert result.verdict == "no_change"
    assert any(w.startswith("run order may hide a change") for w in result.warnings)


def make_run(name: str, avg_fps: float, recorded_at: float | None) -> RunMetrics:
    return RunMetrics(
        name,
        f"{name}.csv",
        "Game.exe",
        "MsBetweenPresents",
        6000,
        60.0,
        avg_fps,
        0.8 * avg_fps,
        0.7 * avg_fps,
        10.0,
        15.0,
        0,
        recorded_at,
    )


def test_recording_order_comes_from_file_times():
    baseline = [make_run("a1", 100, 10.0), make_run("a2", 99, 30.0)]
    candidate = [make_run("b2", 97, 40.0), make_run("b1", 98, 20.0)]
    sorted_a, sorted_b, order = recording_order(baseline, candidate)
    assert order == "ABAB"
    assert [r.name for r in sorted_a] == ["a1", "a2"]
    assert [r.name for r in sorted_b] == ["b1", "b2"]


def test_no_order_without_distinct_file_times():
    links = [make_run("a1", 100, None), make_run("a2", 99, None)]
    copied = [make_run("b1", 98, 5.0), make_run("b2", 97, 5.0)]
    assert recording_order(links, copied) is None
    assert recording_order(copied, [make_run("b3", 96, 6.0), make_run("b4", 95, 7.0)]) is None
