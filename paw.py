"""CLI, generator, and runner for Pydantic Agent Workflows.

`paw.py` owns the end-to-end loop:
1. turn a natural-language task into `.paw` code with Pydantic AI
2. validate the generated restricted Python workflow
3. run it with the public API from `api.py`
4. save `workflow.paw`, `trace.jsonl`, and `result.json`
"""

import argparse
import asyncio
import json
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel
from pydantic_ai import Agent, ModelRetry
from pydantic_core import to_jsonable_python

from api import TIMEOUT, RunContext, make_env
from prompt import GENERATOR_PROMPT
from sandbox import check_sandbox_policy, run_paw

# -------------------------------- Constants --------------------------------- #
DEFAULT_MODEL = "openai-chat:gpt-5.4-mini"


# ------------------------------ Output Models ------------------------------- #
class _GeneratedWorkflow(BaseModel):
    """Structured output returned by the workflow generator agent."""

    code: str


# ----------------------------- Pydantic Backend ----------------------------- #
def _clean_code(code):
    """Strip Markdown code fences from a model-produced workflow."""
    code = code.strip()
    if code.startswith("```"):
        code = code.split("\n", 1)[1].rsplit("```", 1)[0]
    return code.strip()


async def generate_workflow(task, model):
    """Ask Pydantic AI to write a valid `.paw` workflow for `task`."""
    agent = Agent(
        model,
        instructions=GENERATOR_PROMPT,
        output_type=_GeneratedWorkflow,
        retries={"output": 2},
    )

    @agent.output_validator
    def _validate_output(output):
        code = _clean_code(output.code)
        try:
            check_sandbox_policy(code)
        except SyntaxError as exc:
            raise ModelRetry(f"Invalid .paw workflow: {exc}\n\n{code}") from exc
        return _GeneratedWorkflow(code=code)

    result = await agent.run(task)
    return result.output.code


# ----------------------------- Workflow Runner ------------------------------ #
async def run_workflow(
    source,
    args,
    outdir,
    *,
    agent_fn=None,
    model,
    root=".",
):
    """Run `.paw` source and write reproducible workflow artifacts."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "trace.jsonl").write_text("")
    (outdir / "result.json").unlink(missing_ok=True)
    (outdir / "workflow.paw").write_text(source)
    (outdir / "task.txt").write_text(args.get("task", ""))
    ctx = RunContext(args=args, outdir=outdir, agent_fn=agent_fn, model=model, root=root)
    result = to_jsonable_python(await asyncio.wait_for(run_paw(source, make_env(ctx)), TIMEOUT))
    (outdir / "result.json").write_text(json.dumps(result, indent=2))
    return result


# -------------------------- Generated Task Repair --------------------------- #
async def run_task(task, out, model, *, agent_fn=None, root="."):
    """Generate, run, and once-repair a workflow for a plain task prompt."""
    out = Path(out)
    prompt = task
    for attempt in range(2):
        source = await generate_workflow(prompt, model)
        try:
            return await run_workflow(source, {"task": task}, out, agent_fn=agent_fn, model=model, root=root)
        except Exception as exc:
            if attempt:
                raise
            for name in ["workflow.paw", "trace.jsonl"]:
                path = out / name
                if path.exists():
                    path.replace(out / f"failed-{attempt + 1}.{name}")
            prompt = (
                "Repair this .paw workflow. It passed validation but failed "
                f"at runtime with {type(exc).__name__}: {exc}.\n"
                f"Original task:\n{task}\n\nBroken workflow:\n{source}"
            )


# ----------------------------------- CLI ------------------------------------ #
def _run_dir():
    """Return the default timestamped output directory."""
    return Path("runs") / datetime.now().strftime("%Y%m%d-%H%M%S-%f")


async def _amain():
    """Parse CLI args and run either generated or existing `.paw` source."""
    parser = argparse.ArgumentParser(description="Prompt in. Workflow out. Trace saved.")
    parser.add_argument("task", nargs="*", help="task prompt, or omitted with --workflow")
    parser.add_argument("--workflow", help="run an existing .paw file")
    parser.add_argument("--out", default=None, help="output directory")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    ns = parser.parse_args()

    task = " ".join(ns.task)
    out = Path(ns.out) if ns.out else _run_dir()
    if ns.workflow:
        source = Path(ns.workflow).read_text()
        result = await run_workflow(source, {"task": task}, out, model=ns.model, root=".")
    else:
        result = await run_task(task, out, ns.model, root=".")
    print(json.dumps({"out": str(out), "result": result}, indent=2))


def main():
    """Synchronous console-script entrypoint."""
    asyncio.run(_amain())


if __name__ == "__main__":
    main()
