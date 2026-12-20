import asyncio
import sys

import numpy as np
from mcp import Client, StdioServerParameters
from synth import PRESENTMON_DEFAULT, capture_rows, frame_times, write_capture

from goperf.server import mcp


def write_runs(folder, slowdown, rng, runs=5):
    for i in range(runs):
        rows = capture_rows(PRESENTMON_DEFAULT, frame_times(rng, 15, slowdown=slowdown))
        write_capture(folder / f"run{i}.csv", PRESENTMON_DEFAULT, rows)
    return folder


def call(server, tool, arguments):
    async def go():
        async with Client(server) as client:
            tools = await client.list_tools()
            return [t.name for t in tools.tools], await client.call_tool(tool, arguments)

    return asyncio.run(go())


def test_compare_runs_returns_verdict_and_summary(tmp_path):
    rng = np.random.default_rng(7)
    a = write_runs(tmp_path / "a", 0.0, rng)
    b = write_runs(tmp_path / "b", 0.10, rng)

    names, result = call(mcp, "compare_runs", {"baseline": [str(a)], "candidate": [str(b)]})

    assert sorted(names) == ["compare_runs", "list_runs", "summarize_run"]
    assert not result.is_error
    assert result.structured_content["verdict"] == "regression"
    assert result.structured_content["summary"].startswith("Candidate is slower")


def test_missing_file_is_reported_as_a_tool_error(tmp_path):
    _, result = call(mcp, "summarize_run", {"path": str(tmp_path / "nope.csv")})
    assert result.is_error


def test_server_runs_over_stdio(tmp_path):
    path = write_runs(tmp_path, 0.0, np.random.default_rng(1), runs=1) / "run0.csv"
    server = StdioServerParameters(command=sys.executable, args=["-m", "goperf.cli", "mcp"])

    _, result = call(server, "summarize_run", {"path": str(path)})

    assert result.structured_content["application"] == "Game.exe"
    assert result.structured_content["avg_fps"] > 0
