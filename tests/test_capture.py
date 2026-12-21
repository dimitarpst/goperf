from pathlib import Path

import numpy as np
import pytest
from synth import (
    FRAMEVIEW,
    PRESENTMON_DEFAULT,
    PRESENTMON_V1,
    PRESENTMON_V2,
    capture_rows,
    write_capture,
)

from goperf.capture import expand_paths, load_capture, parse_capture, raw_github_url

TIMES = np.array([10.0, 11.0, 12.0, 9.0, 10.5])


@pytest.mark.parametrize(
    ("header", "expected_column"),
    [
        (PRESENTMON_DEFAULT, "MsBetweenPresents"),
        (PRESENTMON_V1, "msBetweenPresents"),
        (PRESENTMON_V2, "FrameTime"),
        (FRAMEVIEW, "MsBetweenPresents"),
    ],
)
def test_reads_each_column_variant(tmp_path, header, expected_column):
    path = write_capture(tmp_path / "run.csv", header, capture_rows(header, TIMES))
    capture = load_capture(path)
    assert capture.column == expected_column
    assert capture.application == "Game.exe"
    np.testing.assert_allclose(capture.frame_times_ms, TIMES)


def test_frameview_without_bom_and_with_padded_cells(tmp_path):
    rows = capture_rows(FRAMEVIEW, TIMES)
    for row in rows:
        row["MsBetweenPresents"] = f" {row['MsBetweenPresents']} "
    path = write_capture(tmp_path / "fv.csv", FRAMEVIEW, rows, bom=False)
    np.testing.assert_allclose(load_capture(path).frame_times_ms, TIMES)


def test_tolerates_rows_longer_or_shorter_than_the_header(tmp_path):
    path = tmp_path / "ragged.csv"
    path.write_text("Application,MsBetweenPresents\nGame.exe,10.0,extra\nGame.exe\nGame.exe,12.0\n")
    capture = load_capture(path)
    np.testing.assert_allclose(capture.frame_times_ms, [10.0, 12.0])
    assert capture.skipped_rows == 1


def test_displayed_skips_frames_that_never_reached_the_screen(tmp_path):
    rows = capture_rows(PRESENTMON_DEFAULT, TIMES)
    rows[2]["MsBetweenDisplayChange"] = "NA"  # dropped frame
    path = write_capture(tmp_path / "run.csv", PRESENTMON_DEFAULT, rows)

    presented = load_capture(path)
    displayed = load_capture(path, displayed=True)
    assert presented.frame_times_ms.size == 5
    assert displayed.column == "MsBetweenDisplayChange"
    assert displayed.frame_times_ms.size == 4
    assert displayed.skipped_rows == 1


def test_v1_dropped_frames_have_zero_display_time(tmp_path):
    rows = capture_rows(PRESENTMON_V1, TIMES)
    rows[0].update(Dropped="1", msBetweenDisplayChange="0.0000")
    path = write_capture(tmp_path / "run.csv", PRESENTMON_V1, rows)
    assert load_capture(path, displayed=True).frame_times_ms.size == 4


def test_generated_frames_are_ignored(tmp_path):
    header = PRESENTMON_DEFAULT[:8] + ["FrameType"] + PRESENTMON_DEFAULT[8:]
    rows = capture_rows(header, TIMES, FrameType="Application")
    generated = capture_rows(header, np.zeros(2), FrameType="Intel XeSS-FG")
    path = write_capture(tmp_path / "fg.csv", header, rows + generated)
    np.testing.assert_allclose(load_capture(path).frame_times_ms, TIMES)


def test_keeps_the_busiest_swap_chain(tmp_path):
    game = capture_rows(PRESENTMON_DEFAULT, TIMES)
    overlay = capture_rows(PRESENTMON_DEFAULT, np.full(2, 100.0), SwapChainAddress="0x99")
    path = write_capture(tmp_path / "run.csv", PRESENTMON_DEFAULT, game + overlay)
    np.testing.assert_allclose(load_capture(path).frame_times_ms, TIMES)


def test_rejects_files_without_a_frame_time_column(tmp_path):
    path = tmp_path / "other.csv"
    path.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError, match="no frame time column"):
        load_capture(path)


def test_expand_paths_accepts_folders_and_globs(tmp_path):
    for name in ("run2.csv", "run1.csv", "notes.txt"):
        (tmp_path / name).write_text("x")
    folder = expand_paths([str(tmp_path)])
    assert [Path(p).name for p in folder] == ["run1.csv", "run2.csv"]
    assert expand_paths([str(tmp_path / "run*.csv")]) == folder
    assert expand_paths(["https://example.com/run.csv"]) == ["https://example.com/run.csv"]
    with pytest.raises(ValueError):
        expand_paths([str(tmp_path / "missing*.csv")])


def test_parse_capture_from_text():
    capture = parse_capture("Application,MsBetweenPresents\nGame.exe,10\nGame.exe,12\n", "pasted")
    np.testing.assert_allclose(capture.frame_times_ms, [10.0, 12.0])
    assert capture.path == "pasted"


def test_github_page_links_become_raw_links():
    page = "https://github.com/me/caps/blob/main/a/run1.csv"
    assert raw_github_url(page) == "https://raw.githubusercontent.com/me/caps/main/a/run1.csv"
    assert raw_github_url("https://example.com/x.csv") == "https://example.com/x.csv"
