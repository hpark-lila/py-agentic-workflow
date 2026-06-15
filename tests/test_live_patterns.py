import asyncio
import os

import pytest
from pattern_topology import _assert_topology

from paw import DEFAULT_MODEL, generate_workflow, run_workflow
from sandbox import check_sandbox_policy

# ---------------------------- Live Pattern Gate ----------------------------- #
pytestmark = [
    pytest.mark.skipif(
        os.getenv("PAW_LIVE_PATTERNS") != "1",
        reason="set PAW_LIVE_PATTERNS=1 to run the expensive pattern eval",
    ),
    pytest.mark.skipif(
        not os.getenv("OPENAI_API_KEY"),
        reason="OPENAI_API_KEY is required for live pattern eval",
    ),
]

_PATTERNS = [
    (
        "01_classify_and_act",
        "Classify this task, route it to the right specialist, then return the route and answer.",
    ),
    (
        "02_fanout_and_synthesize",
        "Audit this repo from three independent angles, then synthesize the highest-leverage improvement.",
    ),
    (
        "03_adversarial_verification",
        "Draft a recommendation, have independent verifiers challenge it, then repair it if needed.",
    ),
    (
        "04_generate_and_filter",
        "Generate many CLI names, dedupe and score them, then return the best five.",
    ),
    (
        "05_tournament",
        "Have several agents solve the same naming task, judge them pairwise, then return the winner.",
    ),
    (
        "06_loop_until_done",
        "Inspect this repo for issues, keep looping until no new high-signal finding remains.",
    ),
]


# ----------------------------- Live Eval Test ------------------------------- #
@pytest.mark.parametrize(("pattern", "prompt"), _PATTERNS)
def test_live_readme_prompt_generates_and_runs_pattern(pattern, prompt, tmp_path):
    async def run():
        for index in range(3):
            out = tmp_path / pattern / str(index + 1)
            source = await generate_workflow(prompt, DEFAULT_MODEL)
            out.mkdir(parents=True, exist_ok=True)
            (out / "workflow.paw").write_text(source)
            (out / "task.txt").write_text(prompt)
            check_sandbox_policy(source)
            _assert_topology(pattern, source)
            await run_workflow(source, {"task": prompt}, out, model=DEFAULT_MODEL)

    asyncio.run(run())
