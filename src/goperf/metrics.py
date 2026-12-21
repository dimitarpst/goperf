"""Per-run metrics computed from one capture's frame times."""

from dataclasses import dataclass, field
from math import ceil
from pathlib import Path

import numpy as np

from goperf.capture import Capture, load_capture

# A stutter is a frame that takes more than STUTTER_FACTOR times the median of the
# STUTTER_WINDOW frames around it. 2.5 is CapFrameX's default factor.
STUTTER_FACTOR = 2.5
STUTTER_WINDOW = 31


@dataclass
class RunMetrics:
    name: str
    path: str
    application: str
    column: str
    frames: int
    duration_s: float
    avg_fps: float
    low_1pct_fps: float
    low_01pct_fps: float
    p50_ms: float
    p99_ms: float
    stutters: int
    recorded_at: float | None = None  # file modification time (Unix seconds); None for links
    warnings: list[str] = field(default_factory=list)


def average_fps(frame_times_ms: np.ndarray) -> float:
    """Frames divided by elapsed time, not the mean of per-frame FPS (that would give
    fast frames too much weight)."""
    return 1000 * frame_times_ms.size / frame_times_ms.sum()


def low_fps(frame_times_ms: np.ndarray, share: float) -> float:
    """1000 / mean frame time of the slowest `share` of frames (0.01 for the 1% low).

    This is the "low average" of CapFrameX, FrameView and Gamers Nexus. Other tools report
    1000 / p99 frame time instead, which comes out the same or higher.
    """
    count = ceil(frame_times_ms.size * share)
    slowest = np.sort(frame_times_ms)[-count:]
    return 1000 / slowest.mean()


def count_stutters(frame_times_ms: np.ndarray) -> int:
    """Count frames much slower than their neighbours.

    Using a local median instead of the whole run's median means a heavy scene that is
    slow for many frames in a row does not count as stutter; only sudden spikes do.
    The first and last STUTTER_WINDOW // 2 frames are not checked.
    """
    if frame_times_ms.size < STUTTER_WINDOW:
        return 0
    half = STUTTER_WINDOW // 2
    windows = np.lib.stride_tricks.sliding_window_view(frame_times_ms, STUTTER_WINDOW)
    local_median = np.median(windows, axis=1)
    return int(np.sum(frame_times_ms[half:-half] > STUTTER_FACTOR * local_median))


def summarize(capture: Capture) -> RunMetrics:
    times = capture.frame_times_ms
    warnings = []
    if capture.skipped_rows:
        warnings.append(f"skipped {capture.skipped_rows} rows with no {capture.column} value")
    if times.size < 1000:
        # The 1% low would average fewer than 10 frames, so one hitch moves it a lot.
        warnings.append(f"only {times.size} frames; the 1% and 0.1% lows are unreliable")
    return RunMetrics(
        name=Path(capture.path.split("?")[0]).stem,  # works for URLs too
        path=str(capture.path),
        application=capture.application,
        column=capture.column,
        frames=int(times.size),
        duration_s=float(times.sum() / 1000),
        avg_fps=float(average_fps(times)),
        low_1pct_fps=float(low_fps(times, 0.01)),
        low_01pct_fps=float(low_fps(times, 0.001)),
        p50_ms=float(np.percentile(times, 50)),
        p99_ms=float(np.percentile(times, 99)),
        stutters=count_stutters(times),
        warnings=warnings,
    )


def load_run(source: str | Path, displayed: bool = False) -> RunMetrics:
    run = summarize(load_capture(source, displayed))
    if not str(source).startswith("https://"):
        run.recorded_at = Path(source).stat().st_mtime
    return run
