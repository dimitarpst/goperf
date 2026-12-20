"""Decide whether a candidate configuration is slower, faster, or not clearly different.

Each run counts as one sample. Frames inside a run are correlated (a heavy scene makes
many frames in a row slow), so treating thousands of frames as independent samples would
make tiny differences look significant. We reduce every run to one number first.
"""

from dataclasses import dataclass, field
from math import comb

import numpy as np
from scipy.stats import mannwhitneyu

from goperf.metrics import RunMetrics

# metric name -> True if a larger value is better
METRICS = {
    "avg_fps": True,
    "low_1pct_fps": True,
    "low_01pct_fps": True,
    "p50_ms": False,
    "p99_ms": False,
}

MIN_RUNS = 3
BOOTSTRAP_RESAMPLES = 10_000


@dataclass
class Comparison:
    metric: str
    verdict: str  # "regression", "improvement", "no_change" or "inconclusive"
    summary: str
    baseline_median: float
    candidate_median: float
    change_pct: float
    ci_low_pct: float
    ci_high_pct: float
    p_value: float
    cliffs_delta: float
    effect_size: str
    threshold_pct: float
    baseline_runs: list[float]
    candidate_runs: list[float]
    warnings: list[str] = field(default_factory=list)


def cliffs_delta(a: np.ndarray, b: np.ndarray) -> float:
    """Share of (a, b) pairs where b is larger, minus the share where b is smaller."""
    diff = np.subtract.outer(b, a)
    return float((np.sum(diff > 0) - np.sum(diff < 0)) / diff.size)


def effect_label(delta: float) -> str:
    # Thresholds from Romano et al. (2006).
    size = abs(delta)
    if size < 0.147:
        return "negligible"
    if size < 0.33:
        return "small"
    if size < 0.474:
        return "medium"
    return "large"


def bootstrap_ci(a: np.ndarray, b: np.ndarray, level: float = 0.95) -> tuple[float, float]:
    """Percentile bootstrap CI of median(b) - median(a), resampling each side separately."""
    rng = np.random.default_rng(0)  # fixed seed: same input, same answer
    med_a = np.median(rng.choice(a, size=(BOOTSTRAP_RESAMPLES, a.size)), axis=1)
    med_b = np.median(rng.choice(b, size=(BOOTSTRAP_RESAMPLES, b.size)), axis=1)
    tail = (1 - level) / 2 * 100
    low, high = np.percentile(med_b - med_a, [tail, 100 - tail])
    return float(low), float(high)


def smallest_p_value(n_a: int, n_b: int) -> float:
    """Best two-sided exact Mann-Whitney p-value: every b above every a (no ties)."""
    return min(1.0, 2 / comb(n_a + n_b, n_a))


def compare_values(
    baseline: list[float],
    candidate: list[float],
    metric: str = "avg_fps",
    threshold_pct: float = 3.0,
    alpha: float = 0.05,
) -> Comparison:
    if metric not in METRICS:
        raise ValueError(f"unknown metric {metric!r}, choose from {sorted(METRICS)}")
    a = np.asarray(baseline, dtype=float)
    b = np.asarray(candidate, dtype=float)
    if a.size < 2 or b.size < 2:
        raise ValueError("need at least 2 runs on each side")

    med_a, med_b = float(np.median(a)), float(np.median(b))
    change_pct = (med_b - med_a) / med_a * 100
    ci_low, ci_high = bootstrap_ci(a, b)
    # Exact test: with a handful of runs the normal approximation is poor, and scipy's
    # default switches to it when values tie, which can push 3 vs 3 below 0.05.
    p_value = float(mannwhitneyu(b, a, alternative="two-sided", method="exact").pvalue)
    delta = cliffs_delta(a, b)

    got_worse = change_pct < 0 if METRICS[metric] else change_pct > 0
    if abs(change_pct) < threshold_pct:
        verdict = "no_change"
    elif p_value >= alpha:
        verdict = "inconclusive"
    else:
        verdict = "regression" if got_worse else "improvement"

    result = Comparison(
        metric=metric,
        verdict=verdict,
        summary="",
        baseline_median=med_a,
        candidate_median=med_b,
        change_pct=change_pct,
        ci_low_pct=ci_low / med_a * 100,
        ci_high_pct=ci_high / med_a * 100,
        p_value=p_value,
        cliffs_delta=delta,
        effect_size=effect_label(delta),
        threshold_pct=threshold_pct,
        baseline_runs=a.tolist(),
        candidate_runs=b.tolist(),
        warnings=_warnings(a, b, threshold_pct, alpha),
    )
    result.summary = _summary(result)
    return result


def compare_runs(
    baseline: list[RunMetrics],
    candidate: list[RunMetrics],
    metric: str = "avg_fps",
    threshold_pct: float = 3.0,
) -> Comparison:
    result = compare_values(
        [getattr(run, metric) for run in baseline],
        [getattr(run, metric) for run in candidate],
        metric,
        threshold_pct,
    )
    apps = sorted({run.application for run in baseline + candidate})
    if len(apps) > 1:
        result.warnings.append(f"runs come from different applications: {', '.join(apps)}")
    return result


def _warnings(a: np.ndarray, b: np.ndarray, threshold_pct: float, alpha: float) -> list[str]:
    warnings = []
    for name, runs in (("baseline", a), ("candidate", b)):
        if runs.size < MIN_RUNS:
            warnings.append(f"only {runs.size} {name} runs; use at least {MIN_RUNS}, 5 is better")
        spread = np.std(runs, ddof=1) / np.mean(runs) * 100
        if spread > threshold_pct:
            warnings.append(
                f"{name} runs vary by {spread:.1f}% (CV), more than the {threshold_pct:g}% "
                "threshold; check for background load, thermals or a different scene"
            )
    best_p = smallest_p_value(a.size, b.size)
    if best_p >= alpha:
        warnings.append(
            f"with {a.size} vs {b.size} runs the smallest possible p-value is {best_p:.2f}, "
            f"so no change can reach p < {alpha}; record more runs"
        )
    return warnings


def _summary(r: Comparison) -> str:
    change = (
        f"{r.metric} {r.change_pct:+.1f}% (95% CI {r.ci_low_pct:+.1f}% to {r.ci_high_pct:+.1f}%)"
    )
    if r.verdict == "no_change":
        return f"No meaningful difference: {change}, below the {r.threshold_pct:g}% threshold."
    if r.verdict == "inconclusive":
        return f"Inconclusive: {change}, but p = {r.p_value:.2f} is not significant."
    word = "slower" if r.verdict == "regression" else "faster"
    return f"Candidate is {word}: {change}, p = {r.p_value:.3f}, {r.effect_size} effect."
