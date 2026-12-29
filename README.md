<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="branding/goperf_logo_sm.svg">
    <img src="branding/goperf_icon.svg" width="120" alt="goperf">
  </picture>
</p>

# goperf

**Tells you if a game got slower between two drivers or settings.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/compare-dark.png">
  <img src="docs/compare-light.png" alt="Average FPS of 5 runs per side. Baseline median 99.3, candidate median 93.4. Verdict: slower, -6.0%. Simulated captures.">
</picture>

goperf compares frame-time captures of a PC game from two configurations, for example
driver A against driver B, and tells you whether B is slower, faster, or not clearly
different. It reads PresentMon CSV files (FrameView works too) and can run as an MCP
server, so an AI assistant can run the comparison for you.

## Install

From a clone of this repository, with Python 3.11 or newer:

```
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -e .
```

## Example (synthetic data)

Put one CSV per run in one folder per configuration, then:

```
goperf compare captures/driver_a captures/driver_b
```

`goperf compare "a/*.csv" "b/*.csv"` works as well. The output below comes from
**synthetic captures**, not a real game: `python tests/synth.py demo` writes 5 runs per
side in PresentMon's CSV format, and B's frame times are 6% longer.

```
baseline
run         avg_fps   low_1pct_fps  low_01pct_fps         p50_ms         p99_ms       stutters
run1           99.3           60.4           26.3           10.0           12.3             11
run2           97.7           47.4           20.2           10.1           12.2             19
run3           98.0           60.0           22.3           10.1           12.3              9
run4          100.7           59.5           23.3            9.9           11.7             10
run5          100.1           54.2           23.0            9.9           11.9             13

candidate
run         avg_fps   low_1pct_fps  low_01pct_fps         p50_ms         p99_ms       stutters
run1           93.4           62.2           27.6           10.6           13.1              7
run2           94.9           59.7           23.2           10.4           12.5              8
run3           93.2           55.2           21.4           10.7           12.7             10
run4           93.4           49.3           20.9           10.6           13.0             15
run5           93.2           56.7           21.0           10.6           13.0              8

Candidate is slower: avg_fps -6.0% (95% CI -7.3% to -4.3%), p = 0.008, large effect.
Cliff's delta -1.00 (large)
recording order AAAAABBBBB, drift alone would give +0.7%
```

Average FPS dropped clearly, while the 1% lows moved around too much between runs to say
anything (`--metric low_1pct_fps` reports that as inconclusive).

The generator (`tests/synth.py`) gives each run its own mean frame time, so reruns
differ by about 1%. Frame times within a run are log-normal and autocorrelated, and 0.2%
of frames are stutter spikes 2.5 to 5 times longer than usual. `--slowdown`, `--runs`,
`--seconds`, `--drift` and `--alternate` change the setup. The tests use the same generator, plus a few real
PresentMon, FrameView, OCAT and CapFrameX files in `tests/fixtures/` to check the parser.

Other options: `--metric` (avg_fps, low_1pct_fps, low_01pct_fps, p50_ms, p99_ms),
`--threshold` (default 3%), `--displayed`, `--order` (see below) and `--json`. `goperf summary FILES` prints
the table for individual runs.

## Run it on your own captures

Download the console app (`PresentMon-<version>-x64.exe`) from
[PresentMon's releases](https://github.com/GameTechDev/PresentMon/releases) and run it
from an administrator PowerShell while the game sits in a repeatable scene, such as its
built-in benchmark or a fixed spot. Turn off V-Sync and frame caps first. One 60-second
run:

```
PresentMon-2.6.1-x64.exe --process_name Game.exe --output_file C:\captures\a\run1.csv --stop_existing_session --no_console_stats --delay 5 --timed 60 --terminate_after_timed
```

Record at least 5 runs per configuration (run1.csv to run5.csv in `a\`, the same in
`b\`), after one warm-up run that you throw away. If switching between A and B is quick
(a setting, not a reinstall), alternate: a1, b1, a2, b2 and so on. Then:

```
goperf compare C:\captures\a C:\captures\b
```

## Use from an AI assistant

goperf is also an MCP server, with these tools:

- `summarize_run(source)`: the metrics table for one capture.
- `compare_runs(baseline, candidate, metric, threshold_pct, order)`: the comparison
  above, on captures.
- `compare_numbers(baseline, candidate, metric, threshold_pct, order)`: the same
  comparison on per-run results you already have, such as five average-FPS numbers per
  side.
- `list_runs(folder)`: local mode only.

Results are JSON, and comparisons include a one-line `summary`.

**Locally**, `goperf mcp` speaks MCP over stdio and can read files on your machine:

```
claude mcp add goperf -- /full/path/to/.venv/Scripts/goperf mcp
```

**Hosted**, `src/goperf/web.py` serves it over HTTP so it can be added as a remote
connector, for example on Vercel (`app.py` is the entry point). Set a long random
`GOPERF_KEY` environment variable, deploy, and connect to `https://<host>/mcp/<GOPERF_KEY>`.
Every other path answers 404. A hosted server does not read its own disk, so captures are
passed as `https://` links; GitHub page links are turned into raw file links.

## How the comparison works

Frames within a run are correlated, so each run is reduced to one number and the run is
the sample. The two sets of runs are compared with an exact two-sided Mann-Whitney U test.
The change is the difference of medians, with a 95% bootstrap confidence interval, and
Cliff's delta gives the effect size. The verdict is regression or improvement only if the
change is at least 3% and p < 0.05; a bigger change that is not significant is
inconclusive. With 3 runs per side p can never go below 0.10, so record at least 5.

On simulated runs (`pytest tests/test_detection.py -s`, 300 trials each, 5 runs per
side): no change was flagged in 0.3% of trials, a 10% slowdown was caught in 100%, a 5%
slowdown in 95%. A 2% slowdown stays under the default threshold; with 10 runs and
`--threshold 1` it is caught in 75%.

### Run order

Runs often drift over a session: the GPU heats up and clocks down, shaders finish
compiling, something starts in the background. If all A runs were recorded first and all
B runs after, that drift looks exactly like B being slower. In the simulation, a drift of
1% per run with no real change was called a regression in 78% of trials.

So goperf looks at the recording order. For files it uses their modification times
(PresentMon writes the file while it records, so that is when each run ended); you can
also pass it with `--order AAAAABBBBB` or `--order ABABABABAB`, and links have no times
unless you do. It fits one trend line per side against position in the session, with a
shared slope, and works out how much of the change that trend explains. If the change
minus that part is below the threshold, the verdict is inconclusive and goperf asks you
to record the sides alternately. It also warns when the drift may be hiding a change.

With the order known, the drift-only case above drops from 78% to 8% false regressions.
The price: with all A runs first, a real 6% slowdown is caught in 92% of trials instead
of nearly all, because a slope from 5 runs per side is rough. With alternating runs the
candidate is barely later than the baseline on average, the drift cancels out, and
nothing is lost (99.7% either way). Chromium's Pinpoint avoids the problem the same way,
by running both sides on the same machine in a randomized, balanced order.

## Metrics

- Frame time is `MsBetweenPresents` (`FrameTime` in `--v2_metrics` files), the time
  between the game's presents. `--displayed` uses `MsBetweenDisplayChange` instead, the
  time between frames reaching the screen.
- Average FPS is frames divided by total time.
- The 1% low is 1000 divided by the mean of the slowest 1% of frame times; the 0.1% low
  likewise. Some tools report 1000 / p99 frame time instead, which comes out higher.
- A stutter is a frame more than 2.5 times the median of the 31 frames around it.

## Limits

- It compares one metric at a time. Checking many metrics and reporting whichever one
  changed raises the false alarm rate.
- The run order check assumes a steady drift. A one-off event, such as a background
  update halfway through, can still fool it, and copied files may lose their times.
- It cannot tell whether runs really used the same scene and settings. It does warn when
  the runs on one side vary by more than the threshold.
- With 5 runs per side the confidence interval is rough, and a 60 s capture has only a
  handful of frames in its 0.1% low.
- Frames from frame generation are ignored for present-to-present times.
- The example and the detection rates come from synthetic data, which shows the method
  works as designed but not how noisy a particular game or machine is.
