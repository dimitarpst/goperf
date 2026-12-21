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
    order: str | None = None  # recording order, e.g. "AAAAABBBBB", if known
    order_shift_pct: float | None = None  # part of change_pct that run order explains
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


def run_order_shift(a: np.ndarray, b: np.ndarray, order: str) -> float:
    """How far a steady drift over the session moves mean(b) away from mean(a).

    `order` lists the runs in the order they were recorded, "A" for a baseline run and
    "B" for a candidate run, e.g. "AAAAABBBBB". The i-th "A" is a[i], the i-th "B" is b[i].

    Runs often get slower (or faster) as a session goes on: the GPU heats up, shaders
    finish compiling, a background task starts. We fit one straight line per side, value
    against position in the session, with a slope shared by both sides. Each side's line
    has its own height, so the A/B difference itself does not count as drift. If the
    candidate runs sat k positions later on average, the drift alone moves them by
    slope * k. This is the time covariate of an analysis of covariance (ANCOVA).
    """
    order = order.strip().upper()
    if set(order) - {"A", "B"} or order.count("A") != a.size or order.count("B") != b.size:
        raise ValueError(
            f"order {order!r} must hold one A per baseline run ({a.size}) "
            f"and one B per candidate run ({b.size})"
        )
    pos_a = np.array([i for i, side in enumerate(order) if side == "A"], dtype=float)
    pos_b = np.array([i for i, side in enumerate(order) if side == "B"], dtype=float)
    dx_a, dx_b = pos_a - pos_a.mean(), pos_b - pos_b.mean()
    # Each side has at least 2 runs at different positions, so this is never zero.
    spread = np.sum(dx_a**2) + np.sum(dx_b**2)
    slope = (np.sum(dx_a * (a - a.mean())) + np.sum(dx_b * (b - b.mean()))) / spread
    return float(slope * (pos_b.mean() - pos_a.mean()))


def compare_values(
    baseline: list[float],
    candidate: list[float],
    metric: str = "avg_fps",
    threshold_pct: float = 3.0,
    alpha: float = 0.05,
    order: str | None = None,
) -> Comparison:
    if metric not in METRICS:
        raise ValueError(f"unknown metric {metric!r}, choose from {sorted(METRICS)}")
    a = np.asarray(baseline, dtype=float)
    b = np.asarray(candidate, dtype=float)
    if a.size < 2 or b.size < 2:
        raise ValueError("need at least 2 runs on each side")
    order = order.strip().upper() if order else None  # "" means unknown too

    med_a, med_b = float(np.median(a)), float(np.median(b))
    change_pct = (med_b - med_a) / med_a * 100
    ci_low, ci_high = bootstrap_ci(a, b)
    # Exact test: with a handful of runs the normal approximation is poor, and scipy's
    # default switches to it when values tie, which can push 3 vs 3 below 0.05.
    p_value = float(mannwhitneyu(b, a, alternative="two-sided", method="exact").pvalue)
    delta = cliffs_delta(a, b)

    shift_pct = None if order is None else run_order_shift(a, b, order) / med_a * 100
    # What the change would be if every run had been recorded at the same point in time.
    adjusted_pct = change_pct if shift_pct is None else change_pct - shift_pct

    got_worse = change_pct < 0 if METRICS[metric] else change_pct > 0
    if abs(change_pct) < threshold_pct:
        verdict = "no_change"
    elif p_value >= alpha or abs(adjusted_pct) < threshold_pct:
        verdict = "inconclusive"
    else:
        verdict = "regression" if got_worse else "improvement"

    warnings = _warnings(a, b, threshold_pct, alpha)
    if shift_pct is not None and abs(change_pct) >= threshold_pct > abs(adjusted_pct):
        warnings.append(
            f"run order can explain this: the runs drift during the session and the sides "
            f"were recorded at different times, which alone moves the candidate by "
            f"{shift_pct:+.1f}%; record the sides alternately (ABABAB...) and compare again"
        )
    elif shift_pct is not None and abs(change_pct) < threshold_pct <= abs(adjusted_pct):
        warnings.append(
            f"run order may hide a change: the runs drift during the session, and without "
            f"that drift the change would be about {adjusted_pct:+.1f}%; record the sides "
            "alternately (ABABAB...) and compare again"
        )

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
        order=order,
        order_shift_pct=shift_pct,
        warnings=warnings,
    )
    result.summary = _summary(result, alpha)
    return result


def recording_order(
    baseline: list[RunMetrics], candidate: list[RunMetrics]
) -> tuple[list[RunMetrics], list[RunMetrics], str] | None:
    """Sort each side by recording time and spell out the order, e.g. "AABABBAB".

    The time is the file's modification time. PresentMon writes the CSV while it
    captures, so that is when the run ended. Links have no such time, and runs that
    share a time stamp (files copied without keeping their times) have no clear order.
    """
    times = [run.recorded_at for run in baseline + candidate]
    if None in times or len(set(times)) < len(times):
        return None
    tagged = sorted(
        [(r.recorded_at, "A", r) for r in baseline] + [(r.recorded_at, "B", r) for r in candidate]
    )
    order = "".join(side for _, side, _ in tagged)
    return (
        [run for _, side, run in tagged if side == "A"],
        [run for _, side, run in tagged if side == "B"],
        order,
    )


def compare_runs(
    baseline: list[RunMetrics],
    candidate: list[RunMetrics],
    metric: str = "avg_fps",
    threshold_pct: float = 3.0,
    order: str | None = None,
) -> Comparison:
    """Compare captures. `order` gives the recording order of the runs as listed; without
    it the order comes from the files' modification times, when they have them."""
    if order is None and (found := recording_order(baseline, candidate)):
        baseline, candidate, order = found
    result = compare_values(
        [getattr(run, metric) for run in baseline],
        [getattr(run, metric) for run in candidate],
        metric,
        threshold_pct,
        order=order,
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


def _summary(r: Comparison, alpha: float) -> str:
    change = (
        f"{r.metric} {r.change_pct:+.1f}% (95% CI {r.ci_low_pct:+.1f}% to {r.ci_high_pct:+.1f}%)"
    )
    if r.verdict == "no_change":
        return f"No meaningful difference: {change}, below the {r.threshold_pct:g}% threshold."
    if r.verdict == "inconclusive" and r.p_value < alpha:
        return (
            f"Inconclusive: {change}, but a drift over the session accounts for "
            f"{r.order_shift_pct:+.1f}% of it; record the sides alternately."
        )
    if r.verdict == "inconclusive":
        return f"Inconclusive: {change}, but p = {r.p_value:.2f} is not significant."
    word = "slower" if r.verdict == "regression" else "faster"
    return f"Candidate is {word}: {change}, p = {r.p_value:.3f}, {r.effect_size} effect."
