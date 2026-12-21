"""Command line: goperf summary, goperf compare, goperf mcp."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from goperf.capture import expand_paths
from goperf.compare import METRICS, compare_runs
from goperf.metrics import RunMetrics, load_run

COLUMNS = ("avg_fps", "low_1pct_fps", "low_01pct_fps", "p50_ms", "p99_ms", "stutters")
DISPLAYED_HELP = "use time between displayed frames instead of time between presents"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="goperf", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    summary = sub.add_parser("summary", help="print metrics for each capture")
    summary.add_argument("paths", nargs="+", help="CSV files, folders or quoted glob patterns")
    summary.add_argument("--displayed", action="store_true", help=DISPLAYED_HELP)

    compare = sub.add_parser("compare", help="compare baseline runs with candidate runs")
    compare.add_argument("paths", nargs="+", help="baseline then candidate: two folders or globs")
    compare.add_argument("--metric", default="avg_fps", choices=sorted(METRICS))
    compare.add_argument("--threshold", type=float, default=3.0, help="practical threshold in %%")
    compare.add_argument("--displayed", action="store_true", help=DISPLAYED_HELP)
    compare.add_argument(
        "--order",
        help="recording order of the runs as listed, e.g. ABABABABAB "
        "(default: from the files' modification times)",
    )
    compare.add_argument("--json", action="store_true", help="print the full result as JSON")

    sub.add_parser("mcp", help="run the MCP server over stdio")

    args = parser.parse_args(argv)
    try:
        if args.command == "summary":
            print_table([load_run(p, args.displayed) for p in expand_paths(args.paths)])
        elif args.command == "compare":
            return run_compare(args)
        else:
            from goperf.server import mcp  # imported here so the CLI starts fast

            mcp.run()
    except (OSError, ValueError) as err:
        print(f"goperf: {err}", file=sys.stderr)
        return 1
    return 0


def split_sides(paths: list[str]) -> tuple[list[str], list[str]]:
    """`goperf compare a/*.csv b/*.csv` reaches us as two patterns in PowerShell, but bash
    expands them into one long list of files. Then we split the list by folder."""
    if len(paths) == 2:
        return [paths[0]], [paths[1]]
    folders = list(dict.fromkeys(str(Path(p).parent) for p in paths))
    if len(folders) != 2:
        raise ValueError("give two folders or globs: baseline first, then candidate")
    return (
        [p for p in paths if str(Path(p).parent) == folders[0]],
        [p for p in paths if str(Path(p).parent) == folders[1]],
    )


def run_compare(args: argparse.Namespace) -> int:
    side_a, side_b = split_sides(args.paths)
    baseline = [load_run(p, args.displayed) for p in expand_paths(side_a)]
    candidate = [load_run(p, args.displayed) for p in expand_paths(side_b)]
    result = compare_runs(baseline, candidate, args.metric, args.threshold, args.order)
    if args.json:
        print(json.dumps(asdict(result), indent=2))
        return 0
    print("baseline")
    print_table(baseline)
    print("\ncandidate")
    print_table(candidate)
    print(f"\n{result.summary}")
    print(f"Cliff's delta {result.cliffs_delta:+.2f} ({result.effect_size})")
    if result.order:
        print(
            f"recording order {result.order}, drift alone would give {result.order_shift_pct:+.1f}%"
        )
    for warning in result.warnings:
        print(f"warning: {warning}")
    return 0


def print_table(runs: list[RunMetrics]) -> None:
    name_width = max(len(run.name) for run in runs)
    print(f"{'run':<{name_width}}  " + "  ".join(f"{col:>13}" for col in COLUMNS))
    for run in runs:
        cells = "  ".join(f"{getattr(run, col):>13.1f}" for col in COLUMNS[:-1])
        cells += f"  {run.stutters:>13}"
        print(f"{run.name:<{name_width}}  {cells}")


if __name__ == "__main__":
    sys.exit(main())
