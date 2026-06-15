"""Public API injected into `.paw` workflow programs.

Allowed workflow surface:
- `args`, `budget`
- `phase(name)`, `log(message)`
- `schema(...)`
- `await agent(prompt, output_type=None, label=None)`
- `await parallel([...])`
- `await pipeline(items, stage1, stage2, ...)`

The API owns orchestration state and trace events. Workflows do not get direct
file, shell, process, or network access; subagents may use the repo tools wired
into Pydantic AI.
"""

import asyncio
import inspect
import json
import time
from dataclasses import dataclass
from pathlib import Path

from pydantic import create_model
from pydantic_ai import Agent
from pydantic_core import to_jsonable_python

from tools import make_tools

# ------------------------------- Public API -------------------------------- #
MAX_AGENTS = 16
MAX_PARALLEL = 8
TIMEOUT = 120
PAW_API = ("args", "budget", "phase", "log", "schema", "agent", "parallel", "pipeline")
_FIELD_TYPES = (str, int, float, bool, list[str])


@dataclass
class RunContext:
    """Shared state for one `.paw` workflow run."""

    args: dict
    outdir: Path
    agent_fn: object
    model: str
    root: str
    current_phase: str | None = None
    agent_count: int = 0

    def __post_init__(self):
        self.outdir = Path(self.outdir)


def schema(model_name, **fields):
    """Create a Pydantic output model from flat Python field types.

    Allowed:
        `schema("Answer", text=str, score=int, confidence=float, tags=list[str])`
    """
    if not isinstance(model_name, str):
        raise ValueError("schema name must be a string")
    if not fields:
        raise ValueError("schema requires at least one field")
    if bad := [value for value in fields.values() if value not in _FIELD_TYPES]:
        raise ValueError(f"unsupported schema type: {bad[0]!r}")
    return create_model(model_name, **{key: (value, ...) for key, value in fields.items()})


def phase(ctx, name):
    """Mark a human-readable workflow phase and write it to `trace.jsonl`."""
    ctx.current_phase = name
    _append_trace(ctx, {"type": "phase", "name": name})


def log(ctx, message):
    """Append a trace log event for the current phase."""
    _append_trace(ctx, {"type": "log", "phase": ctx.current_phase, "message": message})


async def agent(ctx, prompt, output_type=None, label=None):
    """Call one Pydantic AI subagent and trace its structured result."""
    ctx.agent_count += 1
    if ctx.agent_count > MAX_AGENTS:
        raise RuntimeError(f"agent budget exceeded: {MAX_AGENTS}")
    t0 = time.perf_counter()
    if ctx.agent_fn:
        result = ctx.agent_fn(prompt, output_type=output_type, label=label)
    else:
        result = _pydantic_agent(ctx, prompt, output_type=output_type, label=label)
    if inspect.isawaitable(result):
        result = await result
    _append_trace(
        ctx,
        {
            "type": "agent",
            "phase": ctx.current_phase,
            "label": label or str(prompt)[:60],
            "duration_ms": int((time.perf_counter() - t0) * 1000),
            "result": result,
        },
    )
    return result


async def parallel(thunks):
    """Run callables concurrently with a small fixed fan-out limit."""
    thunks = list(thunks)
    sem = asyncio.Semaphore(MAX_PARALLEL)

    async def _one(thunk):
        async with sem:
            value = thunk() if callable(thunk) else thunk
            return await value if inspect.isawaitable(value) else value

    return await asyncio.gather(*(_one(thunk) for thunk in thunks))


async def pipeline(items, *stages):
    """Flow each item through one-argument stages concurrently."""

    async def _flow(item):
        value = item
        for stage in stages:
            value = stage(value)
            if inspect.isawaitable(value):
                value = await value
        return value

    return await parallel([lambda item=item: _flow(item) for item in items])


def make_env(ctx):
    """Return the public primitive names injected into a `.paw` workflow."""
    return {
        "args": ctx.args,
        "budget": {
            "model": ctx.model,
            "max_agents": MAX_AGENTS,
            "max_parallel": MAX_PARALLEL,
            "timeout": TIMEOUT,
        },
        "phase": lambda name: phase(ctx, name),
        "log": lambda message: log(ctx, message),
        "schema": schema,
        "agent": lambda prompt, output_type=None, label=None: agent(ctx, prompt, output_type, label),
        "parallel": parallel,
        "pipeline": pipeline,
    }


# ----------------------------- Private Helpers ----------------------------- #
async def _pydantic_agent(ctx, prompt, output_type=None, label=None):
    """Default Pydantic AI-backed subagent implementation."""
    subagent = Agent(
        ctx.model,
        instructions="You are a concise repo-aware workflow subagent.",
        output_type=output_type or str,
        tools=make_tools(ctx.root),
    )
    result = await subagent.run(prompt)
    return result.output


def _append_trace(ctx, event):
    """Append one JSON event to `trace.jsonl`."""
    with (ctx.outdir / "trace.jsonl").open("a") as f:
        f.write(json.dumps(to_jsonable_python(event)) + "\n")
