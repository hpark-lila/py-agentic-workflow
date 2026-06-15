import asyncio
import json
import os

import pytest

from paw import DEFAULT_MODEL, generate_workflow, run_workflow
from sandbox import check_sandbox_policy

# ------------------------------ Live API Gate ------------------------------- #
pytestmark = [
    pytest.mark.skipif(
        os.getenv("PAW_LIVE") != "1",
        reason="set PAW_LIVE=1 to spend real API calls",
    ),
    pytest.mark.skipif(
        not os.getenv("OPENAI_API_KEY"),
        reason="OPENAI_API_KEY is required for the default live model",
    ),
]


# ------------------------------ Live API Test ------------------------------- #
def test_live_api_generates_runs_and_traces_workflow(tmp_path):
    async def run():
        source = await generate_workflow(
            "Write a tiny .paw workflow. It must call exactly one agent with "
            "output_type=int asking for the integer 7, then return {'value': value}.",
            DEFAULT_MODEL,
        )
        check_sandbox_policy(source)
        result = await run_workflow(source, {"task": "live smoke"}, tmp_path, model=DEFAULT_MODEL)
        trace = [json.loads(line) for line in (tmp_path / "trace.jsonl").read_text().splitlines()]
        return source, result, trace

    source, result, trace = asyncio.run(run())
    agent_events = [event for event in trace if event["type"] == "agent"]

    assert "return" in source
    assert "output_type" in source
    assert result == {"value": 7}
    assert (tmp_path / "workflow.paw").exists()
    assert (tmp_path / "result.json").exists()
    assert len(agent_events) == 1
    assert agent_events[0]["result"] == 7
