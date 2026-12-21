"""MCP server that lets an AI assistant summarize and compare PresentMon captures.

Two ways to run it:
- `goperf mcp` speaks MCP over stdio. A client such as Claude Code starts it as a
  subprocess on your machine, so it can read local files.
- `goperf.web` serves it over HTTP (see web.py). A hosted server must not read its own
  disk, so captures then come as https:// links, or as per-run numbers.

Every tool result is structured JSON; comparisons also carry a one-line `summary`.
"""

from contextlib import contextmanager
from typing import Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from goperf import compare
from goperf.capture import expand_paths
from goperf.compare import Comparison
from goperf.metrics import RunMetrics, load_run

Metric = Literal["avg_fps", "low_1pct_fps", "low_01pct_fps", "p50_ms", "p99_ms"]


@contextmanager
def input_errors():
    """The SDK hides the text of unexpected exceptions from the client. A missing file
    or a bad CSV is the caller's to fix, so pass those messages on as ToolError."""
    try:
        yield
    except (OSError, ValueError) as err:  # OSError covers missing files and failed downloads
        raise ToolError(str(err)) from err


def build_server(hosted: bool = False) -> MCPServer:
    where = "https:// links" if hosted else "files, folders, glob patterns or https:// links"
    mcp = MCPServer(
        "goperf",
        instructions=(
            "Compares PC game frame-time captures (PresentMon CSV files) between two "
            "configurations. Each capture is one run; ask for at least 5 runs per side. "
            f"Captures are given as {where}. Without files, compare_numbers compares "
            "per-run results such as the average FPS of each benchmark run."
        ),
    )

    def sources(patterns: list[str]) -> list[str]:
        if hosted and not all(p.startswith("https://") for p in patterns):
            raise ValueError("this hosted server only reads https:// links to CSV files")
        return expand_paths(patterns)

    if not hosted:

        @mcp.tool()
        def list_runs(folder: str) -> list[str]:
            """List the PresentMon CSV captures in a folder (or matching a glob pattern)."""
            with input_errors():
                return expand_paths([folder])

    @mcp.tool()
    def summarize_run(source: str, displayed: bool = False) -> RunMetrics:
        """Frame-time metrics for one capture (a file path or an https:// link): average
        FPS, 1% and 0.1% lows (average of the slowest 1% / 0.1% of frames), p50/p99 frame
        time and stutter count.

        Frame time is present-to-present (MsBetweenPresents). Set displayed=True to use
        display-to-display time (MsBetweenDisplayChange), i.e. what reached the screen.
        """
        with input_errors():
            return load_run(sources([source])[0], displayed)

    @mcp.tool()
    def compare_runs(
        baseline: list[str],
        candidate: list[str],
        metric: Metric = "avg_fps",
        threshold_pct: float = 3.0,
        displayed: bool = False,
        order: str | None = None,
    ) -> Comparison:
        """Compare baseline captures with candidate captures on one per-run metric. Each
        list holds files, folders, glob patterns or https:// links to CSV files.

        The verdict is "regression" or "improvement" only if the median changed by at
        least threshold_pct and a Mann-Whitney U test gives p < 0.05. A big change
        without significance is "inconclusive" (record more runs); a small one is
        "no_change".

        `order` is the order the runs were recorded in, as listed: "A" for a baseline
        run, "B" for a candidate run, e.g. "AAAAABBBBB". Local files get it from their
        modification times. When it is known, a change that a drift over the session
        explains (all A runs first, then the GPU warmed up) is "inconclusive" too.
        """
        with input_errors():
            runs_a = [load_run(s, displayed) for s in sources(baseline)]
            runs_b = [load_run(s, displayed) for s in sources(candidate)]
            return compare.compare_runs(runs_a, runs_b, metric, threshold_pct, order)

    @mcp.tool()
    def compare_numbers(
        baseline: list[float],
        candidate: list[float],
        metric: Metric = "avg_fps",
        threshold_pct: float = 3.0,
        order: str | None = None,
    ) -> Comparison:
        """Compare per-run results given as numbers, one per run, e.g. the average FPS
        of 5 benchmark runs on each side. `metric` says what the numbers are: FPS
        metrics are better when higher, ms metrics when lower.

        Same verdict rule as compare_runs: at least threshold_pct change and p < 0.05.
        If the user says in what order the runs were recorded, pass it as `order`, e.g.
        "AAAAABBBBB" (all baseline runs first) or "ABABABABAB".
        """
        with input_errors():
            return compare.compare_values(baseline, candidate, metric, threshold_pct, order=order)

    return mcp


mcp = build_server()
