"""MCP server that lets an AI assistant summarize and compare PresentMon captures.

Run it with `goperf mcp`. It speaks MCP over stdio, so a client such as Claude Code
starts it as a subprocess. Every tool result is structured JSON; compare_runs also
carries a one-line `summary` in plain English.
"""

from typing import Literal

from mcp.server import MCPServer

from goperf import compare
from goperf.capture import expand_paths
from goperf.compare import Comparison
from goperf.metrics import RunMetrics, load_run

Metric = Literal["avg_fps", "low_1pct_fps", "low_01pct_fps", "p50_ms", "p99_ms"]

mcp = MCPServer(
    "goperf",
    instructions=(
        "Compares PC game frame-time captures (PresentMon CSV files) between two "
        "configurations. Each capture is one run; ask for at least 5 runs per side. "
        "Paths may be files, folders or glob patterns."
    ),
)


@mcp.tool()
def list_runs(folder: str) -> list[str]:
    """List the PresentMon CSV captures in a folder (or matching a glob pattern)."""
    return [str(path) for path in expand_paths([folder])]


@mcp.tool()
def summarize_run(path: str, displayed: bool = False) -> RunMetrics:
    """Frame-time metrics for one capture: average FPS, 1% and 0.1% lows (average of the
    slowest 1% / 0.1% of frames), p50/p99 frame time and stutter count.

    Frame time is present-to-present (MsBetweenPresents). Set displayed=True to use
    display-to-display time (MsBetweenDisplayChange), i.e. what reached the screen.
    """
    return load_run(path, displayed)


@mcp.tool()
def compare_runs(
    baseline: list[str],
    candidate: list[str],
    metric: Metric = "avg_fps",
    threshold_pct: float = 3.0,
    displayed: bool = False,
) -> Comparison:
    """Compare baseline runs with candidate runs on one per-run metric.

    The verdict is "regression" or "improvement" only if the median changed by at least
    threshold_pct and a Mann-Whitney U test gives p < 0.05. A big change without
    significance is "inconclusive" (record more runs); a small one is "no_change".
    Each list holds files, folders or glob patterns.
    """
    runs_a = [load_run(p, displayed) for p in expand_paths(baseline)]
    runs_b = [load_run(p, displayed) for p in expand_paths(candidate)]
    return compare.compare_runs(runs_a, runs_b, metric, threshold_pct)
