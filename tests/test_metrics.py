import numpy as np
import pytest
from synth import PRESENTMON_DEFAULT, capture_rows, frame_times, write_capture

from goperf.metrics import average_fps, count_stutters, load_run, low_fps


def test_average_fps_is_frames_over_time():
    # 3 frames in 40 ms is 75 FPS. Averaging per-frame FPS (100, 100, 50) would give 83.
    assert average_fps(np.array([10.0, 10.0, 20.0])) == pytest.approx(75.0)


def test_lows_average_the_slowest_frames():
    times = np.array([10.0] * 990 + [50.0] * 5 + [30.0] * 5)
    assert low_fps(times, 0.01) == pytest.approx(1000 / 40)  # mean of the 10 slowest
    assert low_fps(times, 0.001) == pytest.approx(1000 / 50)  # the single slowest


def test_low_rounds_the_frame_count_up():
    times = np.array([10.0] * 148 + [40.0, 20.0])
    assert low_fps(times, 0.01) == pytest.approx(1000 / 30)  # ceil(1.5) = 2 frames


def test_spikes_count_as_stutters_but_heavy_scenes_do_not():
    times = np.full(300, 10.0)
    times[[50, 120, 200]] = 40.0  # three sudden spikes
    times[220:280] = 22.0  # a heavier scene, not a stutter
    assert count_stutters(times) == 3


def test_load_run_end_to_end(tmp_path):
    times = frame_times(np.random.default_rng(3), seconds=20)
    path = write_capture(
        tmp_path / "run.csv", PRESENTMON_DEFAULT, capture_rows(PRESENTMON_DEFAULT, times)
    )
    run = load_run(path)
    assert run.name == "run"
    assert run.frames == times.size
    assert run.avg_fps == pytest.approx(1000 * times.size / times.sum())
    assert run.low_01pct_fps < run.low_1pct_fps < run.avg_fps
    assert run.p50_ms < run.p99_ms
    assert run.warnings == []
