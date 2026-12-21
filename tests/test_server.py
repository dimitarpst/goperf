import asyncio
import socket
import sys
import threading
import time

import numpy as np
import pytest
import uvicorn
from mcp import Client, StdioServerParameters
from synth import PRESENTMON_DEFAULT, capture_rows, frame_times, write_capture

from goperf.server import build_server, mcp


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

    assert sorted(names) == ["compare_numbers", "compare_runs", "list_runs", "summarize_run"]
    assert not result.is_error
    assert result.structured_content["verdict"] == "regression"
    assert result.structured_content["summary"].startswith("Candidate is slower")


def test_compare_numbers():
    numbers = {"baseline": [120.1, 119.8, 120.5, 120.3, 119.9], "candidate": [110.2, 110.9, 110.4]}
    _, result = call(mcp, "compare_numbers", numbers)
    assert result.structured_content["change_pct"] < -7


def test_compare_numbers_with_recording_order():
    numbers = {"baseline": [100, 99, 98, 97, 96], "candidate": [95, 94, 93, 92, 91]}
    _, result = call(mcp, "compare_numbers", {**numbers, "order": "AAAAABBBBB"})
    assert result.structured_content["verdict"] == "inconclusive"

    _, result = call(mcp, "compare_numbers", {**numbers, "order": "ABAB"})
    assert result.is_error
    assert "one A per baseline run" in result.content[0].text


def test_missing_file_is_reported_as_a_tool_error(tmp_path):
    _, result = call(mcp, "summarize_run", {"source": str(tmp_path / "nope.csv")})
    assert result.is_error
    assert "nope.csv" in result.content[0].text


def test_hosted_server_does_not_read_its_own_disk(tmp_path):
    path = write_runs(tmp_path, 0.0, np.random.default_rng(1), runs=1) / "run0.csv"
    names, result = call(build_server(hosted=True), "summarize_run", {"source": str(path)})
    assert "list_runs" not in names
    assert result.is_error
    assert "https://" in result.content[0].text


def test_server_runs_over_stdio(tmp_path):
    path = write_runs(tmp_path, 0.0, np.random.default_rng(1), runs=1) / "run0.csv"
    server = StdioServerParameters(command=sys.executable, args=["-m", "goperf.cli", "mcp"])

    _, result = call(server, "summarize_run", {"source": str(path)})

    assert result.structured_content["application"] == "Game.exe"
    assert result.structured_content["avg_fps"] > 0


@pytest.fixture
def web_server(monkeypatch):
    """Run goperf.web on a free localhost port, the way the host would."""
    monkeypatch.setenv("GOPERF_KEY", "test-key")
    from goperf.web import app

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join()


def test_web_needs_the_key_in_the_url(web_server):
    names, result = call(
        f"{web_server}/mcp/test-key",
        "compare_numbers",
        {
            "baseline": [100.0, 101.0, 100.5, 99.8, 100.2],
            "candidate": [90.0, 91.0, 90.5, 89.8, 90.2],
        },
    )
    assert "list_runs" not in names
    assert result.structured_content["verdict"] == "regression"

    with pytest.raises(Exception):  # noqa: B017 - any connection error will do
        call(f"{web_server}/mcp/wrong-key", "compare_numbers", {"baseline": [], "candidate": []})
