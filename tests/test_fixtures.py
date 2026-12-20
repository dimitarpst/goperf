"""Real files from other tools (see fixtures/README.md for where each one comes from)."""

from pathlib import Path

import pytest

from goperf.capture import load_capture
from goperf.metrics import load_run

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize(
    ("name", "column", "application", "frames", "first_ms"),
    [
        ("presentmon-2.6-default.csv", "MsBetweenPresents", "dwm.exe", 25, 16.6083),
        ("presentmon-2.6-v2-metrics.csv", "FrameTime", "dwm.exe", 25, 16.6331),
        ("presentmon-v1-metrics.csv", "msBetweenPresents", "dwm.exe", 26, 16.6083),
        ("frameview-1.6-excerpt.csv", "MsBetweenPresents", "re4.exe", 5, 3.912),
        ("capframex-export.csv", "MsBetweenPresents", "game.exe", 5, 10.0),
        ("ocat-export.csv", "MsBetweenPresents", "game.exe", 5, 10.0),
    ],
)
def test_reads_real_files(name, column, application, frames, first_ms):
    capture = load_capture(FIXTURES / name)
    assert capture.column == column
    assert capture.application == application
    assert capture.frame_times_ms.size == frames
    assert capture.frame_times_ms[0] == pytest.approx(first_ms)


@pytest.mark.parametrize(
    ("name", "column"),
    [
        ("presentmon-2.6-default.csv", "MsBetweenDisplayChange"),
        ("presentmon-2.6-v2-metrics.csv", "DisplayedTime"),
        ("presentmon-v1-metrics.csv", "msBetweenDisplayChange"),
        ("frameview-1.6-excerpt.csv", "MsBetweenDisplayChange"),
    ],
)
def test_reads_display_times(name, column):
    assert load_capture(FIXTURES / name, displayed=True).column == column


def test_multi_process_trace_keeps_the_busiest_swap_chain():
    # Trace 1 has no --process_name filter: two dwm.exe swap chains plus Presenter.exe
    # and devenv.exe. The busiest swap chain has 25 rows.
    capture = load_capture(FIXTURES / "presentmon-2.6-default.csv")
    assert capture.frame_times_ms.size == 25


def test_ragged_hitch_row_is_kept_and_counted():
    # The third row has one cell too many and a 1000 ms frame time.
    run = load_run(FIXTURES / "capframex-export.csv")
    assert run.frames == 5
    assert run.low_01pct_fps == pytest.approx(1.0)
    assert any("unreliable" in warning for warning in run.warnings)
