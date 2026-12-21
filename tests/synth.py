"""Synthetic PresentMon-style captures for the tests and the README example.

Each run has:
- its own mean frame time (repeated runs differ by about 1%, like real reruns),
- log-normal frame-to-frame noise that is correlated over time (AR(1), phi = 0.95),
- rare stutter spikes (0.2% of frames take 2.5 to 5 times longer).
A slowdown multiplies every frame time of the candidate runs. A drift makes every run a
little slower than the one before it, like a GPU heating up over a session. Each file's
modification time is set to when that run would have ended (runs 90 s apart).

    python tests/synth.py demo --slowdown 0.06 --runs 5 --seconds 60
    python tests/synth.py drift --slowdown 0 --drift 0.01
"""

import argparse
import csv
import os
from pathlib import Path

import numpy as np
from scipy.signal import lfilter

# Header lines as written by PresentMon 2.6.1 (see PresentMon/CsvOutput.cpp) and FrameView.
PRESENTMON_DEFAULT = (
    "Application,ProcessID,SwapChainAddress,PresentRuntime,SyncInterval,PresentFlags,"
    "AllowsTearing,PresentMode,TimeInMs,MsBetweenSimulationStart,MsBetweenPresents,"
    "MsBetweenDisplayChange,MsInPresentAPI,MsRenderPresentLatency,MsUntilDisplayed,"
    "CPUStartTimeInMs,MsBetweenAppStart,MsCPUBusy,MsCPUWait,MsGPULatency,MsGPUTime,MsGPUBusy,"
    "MsGPUWait,MsAnimationError,AnimationTime,MsFlipDelay,MsAllInputToPhotonLatency,"
    "MsClickToPhotonLatency"
).split(",")
PRESENTMON_V1 = (
    "Application,ProcessID,SwapChainAddress,Runtime,SyncInterval,PresentFlags,Dropped,"
    "TimeInSeconds,msInPresentAPI,msBetweenPresents,AllowsTearing,PresentMode,"
    "msUntilRenderComplete,msUntilDisplayed,msBetweenDisplayChange,msFlipDelay,"
    "msUntilRenderStart,msGPUActive,msSinceInput"
).split(",")
PRESENTMON_V2 = (
    "Application,ProcessID,SwapChainAddress,PresentRuntime,SyncInterval,PresentFlags,"
    "AllowsTearing,PresentMode,CPUStartTime,FrameTime,CPUBusy,CPUWait,GPULatency,GPUTime,"
    "GPUBusy,GPUWait,DisplayLatency,DisplayedTime,AnimationError,AnimationTime,MsFlipDelay,"
    "AllInputToPhotonLatency,ClickToPhotonLatency"
).split(",")
FRAMEVIEW = (
    "Application,GPU,CPU,Resolution,Runtime,AllowsTearing,ProcessID,SwapChainAddress,"
    "SyncInterval,PresentFlags,PresentMode,Dropped,FlipToken,TimeInSeconds,"
    "MsBetweenSimulationStart,MsBetweenPresents,MsBetweenDisplayChange,MsFlipDelay,"
    "MsInPresentAPI,MsRenderPresentLatency,MsUntilDisplayed,Render Queue Depth,MsPCLatency,"
    "Frame Gen Multiplier,GPU0Clk(MHz),GPU0Util(%),CPUClk(MHz),CPUUtil(%)"
).split(",")

FRAME_COLUMNS = {"msbetweenpresents", "frametime", "msbetweendisplaychange", "displayedtime"}
TIME_COLUMNS = {"timeinms", "timeinseconds", "cpustarttime", "cpustarttimeinms"}


def frame_times(
    rng: np.random.Generator,
    seconds: float = 30,
    base_ms: float = 10.0,
    slowdown: float = 0.0,
    run_sd: float = 0.01,
) -> np.ndarray:
    mean = base_ms * (1 + slowdown) * (1 + rng.normal(0, run_sd))
    n = int(seconds * 1000 / mean)
    phi, frame_sd = 0.95, 0.08
    shocks = rng.normal(0, frame_sd * np.sqrt(1 - phi**2), n)
    times = mean * np.exp(lfilter([1], [1, -phi], shocks))
    spikes = rng.random(n) < 0.002
    times[spikes] *= rng.uniform(2.5, 5, spikes.sum())
    return times


def capture_rows(header: list[str], times, app: str = "Game.exe", **fixed) -> list[dict]:
    """One row per frame. Frame-time columns get the frame time, other columns a filler;
    `fixed` overrides any column for every row."""
    elapsed = np.concatenate([[0.0], np.cumsum(times[:-1])])
    rows = []
    for t, ms in zip(elapsed, times, strict=True):
        row = {}
        for col in header:
            if col.lower() in FRAME_COLUMNS:
                row[col] = f"{ms:.4f}"
            elif col.lower() in TIME_COLUMNS:
                row[col] = f"{t / 1000:.6f}" if col == "TimeInSeconds" else f"{t:.4f}"
            else:
                row[col] = "0"
        row.update(Application=app, ProcessID="1234", SwapChainAddress="0x21D5A3B1C40")
        row.update(fixed)
        rows.append(row)
    return rows


def write_capture(path: Path, header: list[str], rows: list[dict], bom: bool = True) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    # PresentMon writes a UTF-8 byte order mark, FrameView does not.
    with path.open("w", newline="", encoding="utf-8-sig" if bom else "utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Write synthetic A/B captures.")
    parser.add_argument("out", nargs="?", default="demo", help="output folder")
    parser.add_argument("--slowdown", type=float, default=0.06, help="0.06 = 6%% slower")
    parser.add_argument("--runs", type=int, default=5, help="runs per side")
    parser.add_argument("--seconds", type=float, default=60, help="length of each run")
    parser.add_argument("--drift", type=float, default=0.0, help="0.01 = 1%% slower per run")
    parser.add_argument("--alternate", action="store_true", help="record ABAB... not AA..BB")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rng = np.random.default_rng(args.seed)
    out = Path(args.out)
    runs = [(side, run) for side in "ab" for run in range(1, args.runs + 1)]
    if args.alternate:
        runs.sort(key=lambda r: r[1])  # a1 b1 a2 b2 ...
    session_start = 1_767_225_600  # 2026-01-01 00:00 UTC
    for position, (side, run) in enumerate(runs):
        slowdown = args.slowdown if side == "b" else 0.0
        times = frame_times(rng, args.seconds, slowdown=drifted(slowdown, args.drift, position))
        rows = capture_rows(PRESENTMON_DEFAULT, times)
        path = write_capture(out / side / f"run{run}.csv", PRESENTMON_DEFAULT, rows)
        ended = session_start + 90 * (position + 1)
        os.utime(path, (ended, ended))
    print(f"wrote {args.runs} runs each to {out / 'a'} and {out / 'b'}")


def drifted(slowdown: float, drift: float, position: int) -> float:
    """Total slowdown of the run at `position` in the session (0 = first run)."""
    return (1 + slowdown) * (1 + drift * position) - 1


if __name__ == "__main__":
    main()
