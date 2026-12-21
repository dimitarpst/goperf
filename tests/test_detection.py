"""Check the decision rule on simulated runs where we know the truth.

These print their rates; run `pytest tests/test_detection.py -s` to see them.
"""

from collections import Counter

import numpy as np
import pytest
from synth import drifted, frame_times

from goperf.compare import compare_values
from goperf.metrics import average_fps

TRIALS = 300


def simulate(slowdown: float, runs: int, threshold_pct: float = 3.0, seed: int = 0) -> Counter:
    """Verdict counts over TRIALS comparisons of `runs` vs `runs` simulated captures."""
    rng = np.random.default_rng(seed)
    verdicts = Counter()
    for _ in range(TRIALS):
        a = [average_fps(frame_times(rng)) for _ in range(runs)]
        b = [average_fps(frame_times(rng, slowdown=slowdown)) for _ in range(runs)]
        verdicts[compare_values(a, b, threshold_pct=threshold_pct).verdict] += 1
    return verdicts


def report(label: str, verdicts: Counter) -> None:
    rates = ", ".join(f"{k} {v / TRIALS:.1%}" for k, v in sorted(verdicts.items()))
    print(f"\n{label}: {rates}")


@pytest.mark.parametrize("runs", [3, 5, 10])
def test_pure_noise_does_not_raise_false_alarms(runs):
    verdicts = simulate(0.0, runs, seed=runs)
    report(f"A vs A, {runs} runs each", verdicts)
    false_alarms = verdicts["regression"] + verdicts["improvement"]
    assert false_alarms / TRIALS <= 0.01


@pytest.mark.parametrize(
    ("slowdown", "threshold_pct", "runs", "min_rate"),
    [
        (0.10, 3.0, 5, 0.99),
        (0.05, 3.0, 5, 0.90),
        (0.02, 1.0, 10, 0.65),  # a 2% change needs a lower threshold and more runs
    ],
)
def test_injected_slowdowns_are_detected(slowdown, threshold_pct, runs, min_rate):
    verdicts = simulate(slowdown, runs, threshold_pct)
    report(f"{slowdown:.0%} slower, {runs} runs, {threshold_pct:g}% threshold", verdicts)
    assert verdicts["regression"] / TRIALS >= min_rate
    assert verdicts["improvement"] == 0


def test_two_percent_stays_below_the_default_threshold():
    verdicts = simulate(0.02, runs=5)
    report("2% slower, 5 runs, 3% threshold", verdicts)
    assert verdicts["regression"] / TRIALS <= 0.20


def test_three_runs_can_only_be_inconclusive():
    verdicts = simulate(0.10, runs=3)
    report("10% slower, 3 runs", verdicts)
    assert verdicts["inconclusive"] == TRIALS


def simulate_session(slowdown: float, drift: float, order: str, use_order: bool = True) -> Counter:
    """Like simulate, but runs are recorded in `order` and get `drift` slower per run."""
    rng = np.random.default_rng(1)
    verdicts = Counter()
    for _ in range(TRIALS):
        runs = {"A": [], "B": []}
        for position, side in enumerate(order):
            total = drifted(slowdown if side == "B" else 0.0, drift, position)
            runs[side].append(average_fps(frame_times(rng, slowdown=total)))
        result = compare_values(runs["A"], runs["B"], order=order if use_order else None)
        verdicts[result.verdict] += 1
    return verdicts


def test_drift_over_the_session_is_not_a_regression():
    # All baseline runs first, then the GPU heats up: 1% slower per run, no real change.
    blind = simulate_session(0.0, 0.01, "AAAAABBBBB", use_order=False)
    report("drift 1%/run, AAAAABBBBB, order ignored", blind)
    assert blind["regression"] / TRIALS >= 0.7  # the problem this check exists for

    verdicts = simulate_session(0.0, 0.01, "AAAAABBBBB")
    report("drift 1%/run, AAAAABBBBB, order known", verdicts)
    assert (verdicts["regression"] + verdicts["improvement"]) / TRIALS <= 0.10


def test_order_check_costs_little_and_nothing_when_alternating():
    # With all A runs first, drift and a real change look alike, so a few real
    # slowdowns become "inconclusive". Alternating the sides removes that cost.
    blocked = simulate_session(0.06, 0.0, "AAAAABBBBB")
    report("6% slower, no drift, AAAAABBBBB, order known", blocked)
    assert blocked["regression"] / TRIALS >= 0.90

    alternating = simulate_session(0.06, 0.0, "ABABABABAB")
    report("6% slower, no drift, ABABABABAB, order known", alternating)
    assert alternating["regression"] / TRIALS >= 0.99
