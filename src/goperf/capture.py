"""Load a PresentMon (or FrameView) CSV capture into an array of frame times in ms."""

import csv
import glob
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# Column names are matched case-insensitively, first match wins.
# MsBetweenPresents: PresentMon 1.x (as msBetweenPresents), 2.3.1+ default, FrameView.
# FrameTime: PresentMon 2.0-2.3.0, or newer versions run with --v2_metrics.
PRESENT_COLUMNS = ("msbetweenpresents", "frametime")
# Time between frames reaching the screen, i.e. what the player actually sees.
DISPLAY_COLUMNS = ("msbetweendisplaychange", "displayedtime")


@dataclass
class Capture:
    path: Path
    application: str
    column: str
    frame_times_ms: np.ndarray
    skipped_rows: int


def load_capture(path: str | Path, displayed: bool = False) -> Capture:
    """Read one CSV. With displayed=True use display-to-display time instead of
    present-to-present time; frames that never reached the screen are then skipped."""
    path = Path(path)
    with path.open(newline="", encoding="utf-8-sig") as f:
        # CapFrameX exports start with "//Key=value" metadata lines before the header.
        lines = (line for line in f if not line.startswith("//"))
        rows = [_clean(row) for row in csv.DictReader(lines)]
    if not rows:
        raise ValueError(f"{path}: no frames in file")

    column = _find_column(rows[0].keys(), DISPLAY_COLUMNS if displayed else PRESENT_COLUMNS)
    if column is None:
        raise ValueError(f"{path}: no frame time column, is this a PresentMon CSV?")
    rows = _main_swap_chain(rows)
    if not displayed and "FrameType" in rows[0]:
        # Frame generation adds rows for generated frames with a frame time of 0.
        rows = [row for row in rows if row["FrameType"] == "Application"]

    times = [_to_ms(row[column]) for row in rows]
    valid = [t for t in times if t is not None]
    if not valid:
        raise ValueError(f"{path}: column {column} has no valid values")
    return Capture(
        path=path,
        application=rows[0].get("Application", "unknown"),
        column=column,
        frame_times_ms=np.array(valid),
        skipped_rows=len(times) - len(valid),
    )


def expand_paths(patterns: list[str]) -> list[Path]:
    """Turn folders, glob patterns and file names into a sorted list of CSV files."""
    paths: list[Path] = []
    for pattern in patterns:
        if Path(pattern).is_dir():
            paths += sorted(Path(pattern).glob("*.csv"))
        elif any(char in pattern for char in "*?["):
            paths += sorted(Path(p) for p in glob.glob(pattern))
        else:
            paths.append(Path(pattern))
    if not paths:
        raise ValueError(f"no CSV files found in {patterns}")
    return paths


def _clean(row: dict) -> dict[str, str]:
    """Strip padding (FrameView pads some cells). Cells past the end of the header land
    under the key None and are dropped; missing cells come back as None and become ""."""
    return {k.strip(): (v or "").strip() for k, v in row.items() if k is not None}


def _find_column(header, candidates: tuple[str, ...]) -> str | None:
    by_lower = {name.lower(): name for name in header}
    return next((by_lower[c] for c in candidates if c in by_lower), None)


def _main_swap_chain(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Keep the swap chain with the most frames. Launchers and overlays can show up as
    extra swap chains in the same capture."""
    biggest, _ = Counter(map(_swap_chain, rows)).most_common(1)[0]
    return [row for row in rows if _swap_chain(row) == biggest]


def _swap_chain(row: dict[str, str]) -> tuple[str | None, str | None]:
    return row.get("ProcessID"), row.get("SwapChainAddress")


def _to_ms(value: str) -> float | None:
    """PresentMon writes NA for missing values; v1 and FrameView write 0 instead."""
    try:
        ms = float(value)
    except ValueError:
        return None
    return ms if ms > 0 else None
