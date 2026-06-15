"""Run live PAW pattern evals and write raw artifacts plus a report."""

import argparse
import ast
import asyncio
import json
import sys
import time
import traceback
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "tests"))

from pattern_topology import _topology_issues  # noqa: E402

from paw import DEFAULT_MODEL, generate_workflow, run_workflow  # noqa: E402
from sandbox import check_sandbox_policy  # noqa: E402

# --------------------------------- Prompts ---------------------------------- #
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


# ------------------------------ AST Metrics -------------------------------- #
def _calls_named(tree, name):
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == name
    ]


def _constant_kw(call, name):
    for kw in call.keywords:
        if kw.arg == name and isinstance(kw.value, ast.Constant):
            return str(kw.value.value)
    return None


def _metrics(source):
    tree = ast.parse(source)
    phases = [
        str(call.args[0].value)
        for call in _calls_named(tree, "phase")
        if call.args and isinstance(call.args[0], ast.Constant)
    ]
    labels = [label for call in _calls_named(tree, "agent") if (label := _constant_kw(call, "label"))]
    return_keys = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Dict):
            return_keys = [key.value if isinstance(key, ast.Constant) else "<expr>" for key in node.value.keys]
    return {
        "lines": source.count("\n") + 1,
        "agent_calls": len(_calls_named(tree, "agent")),
        "parallel_calls": len(_calls_named(tree, "parallel")),
        "pipeline_calls": len(_calls_named(tree, "pipeline")),
        "schema_calls": len(_calls_named(tree, "schema")),
        "function_defs": sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in ast.walk(tree)),
        "lambda_count": sum(isinstance(n, ast.Lambda) for n in ast.walk(tree)),
        "if_count": sum(isinstance(n, ast.If) for n in ast.walk(tree)),
        "loop_count": sum(isinstance(n, (ast.For, ast.While)) for n in ast.walk(tree)),
        "try_count": sum(isinstance(n, ast.Try) for n in ast.walk(tree)),
        "phases": phases,
        "labels": labels,
        "return_keys": return_keys,
    }


# ----------------------------- Eval Helpers -------------------------------- #
def _classify_error(error):
    if not error:
        return None
    if "invalid schema" in error or "ValidationError" in error or "AttributeError" in error:
        return "runtime_schema_error"
    if "SyntaxError" in error or "NameError" in error or "TypeError" in error:
        return "runtime_python_error"
    if "Model" in error or "UnexpectedModelBehavior" in error:
        return "runtime_model_error"
    return "runtime_error"


def _result_ok(result):
    if result is None:
        return False
    return not (isinstance(result, (dict, list, str)) and len(result) == 0)


async def _eval_one(pattern, prompt, index, out, model):
    row = {"pattern": pattern, "prompt": prompt, "index": index, "dir": str(out)}
    out.mkdir(parents=True, exist_ok=True)
    (out / "task.txt").write_text(prompt)
    try:
        source = await generate_workflow(prompt, model)
        (out / "generated.paw").write_text(source)
        row["generation"] = True
        row["generated_metrics"] = _metrics(source)
    except Exception as exc:
        row.update(generation=False, error_type="generation_error", error=str(exc))
        (out / "error.txt").write_text(traceback.format_exc())
        return row

    try:
        check_sandbox_policy(source)
        row["validation"] = True
    except Exception as exc:
        row.update(validation=False, error_type="validation_error", error=str(exc))
        (out / "error.txt").write_text(traceback.format_exc())
        return row

    issues = _topology_issues(pattern, source)
    row["topology"] = not issues
    row["topology_issues"] = issues

    try:
        result = await run_workflow(source, {"task": prompt}, out, model=model)
        trace = [json.loads(line) for line in (out / "trace.jsonl").read_text().splitlines()]
        row.update(
            runtime=True,
            trace=any(event.get("type") == "agent" for event in trace),
            trace_agent_events=sum(event.get("type") == "agent" for event in trace),
            result=_result_ok(result),
            result_keys=list(result) if isinstance(result, dict) else [],
        )
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        row.update(runtime=False, trace=False, result=False, error=error, error_type=_classify_error(error))
        (out / "error.txt").write_text(traceback.format_exc())

    row["strict_pass"] = all(
        row.get(key) for key in ["generation", "validation", "topology", "runtime", "trace", "result"]
    )
    return row


def _add_example_metrics(rows):
    for row in rows:
        source = Path(row.get("dir", "")) / "generated.paw"
        if source.exists():
            issues = _topology_issues(row["pattern"], source.read_text())
            row["topology"] = not issues
            row["topology_issues"] = issues
            row["strict_pass"] = all(
                row.get(key) for key in ["generation", "validation", "topology", "runtime", "trace", "result"]
            )
        path = Path("examples") / f"{row['pattern']}.paw"
        if path.exists():
            row["example_metrics"] = _metrics(path.read_text())
    return rows


# ------------------------------- Reporting --------------------------------- #
def _report(rows, out, started, model):
    total = len(rows)
    strict = sum(row.get("strict_pass", False) for row in rows)
    validation_escapes = [
        row
        for row in rows
        if row.get("validation")
        and not row.get("runtime")
        and row.get("error_type") in {"runtime_schema_error", "runtime_python_error"}
    ]
    lines = [
        f"# PAW Live Pattern Eval - {started}",
        "",
        f"Model: `{model}`",
        f"Raw artifacts: `{out}`",
        "",
        "## Summary",
        "",
        "| metric | value |",
        "| --- | ---: |",
        f"| strict pass | {strict}/{total} |",
        f"| generation pass | {sum(row.get('generation', False) for row in rows)}/{total} |",
        f"| validation pass | {sum(row.get('validation', False) for row in rows)}/{total} |",
        f"| topology pass | {sum(row.get('topology', False) for row in rows)}/{total} |",
        f"| runtime pass | {sum(row.get('runtime', False) for row in rows)}/{total} |",
        f"| validation escapes | {len(validation_escapes)} |",
        "",
        "## Runs",
        "",
        "| pattern | run | strict | validation | topology | runtime | error |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in rows:
        error = (row.get("error") or "; ".join(row.get("topology_issues", [])))[:120]
        lines.append(
            f"| {row['pattern']} | {row['index']} | {row.get('strict_pass', False)} | "
            f"{row.get('validation', False)} | {row.get('topology', False)} | "
            f"{row.get('runtime', False)} | {error} |"
        )
    lines += [
        "",
        "## Raw Vs Curated",
        "",
        "| pattern | run | lines | example lines | agent calls | example agent calls | return keys |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in rows:
        gen = row.get("generated_metrics", {})
        ex = row.get("example_metrics", {})
        lines.append(
            f"| {row['pattern']} | {row['index']} | {gen.get('lines', '')} | {ex.get('lines', '')} | "
            f"{gen.get('agent_calls', '')} | {ex.get('agent_calls', '')} | {', '.join(gen.get('return_keys', []))} |"
        )
    lines += [
        "",
        "## Failure Taxonomy",
        "",
    ]
    counts = {}
    for row in rows:
        if row.get("strict_pass"):
            continue
        key = row.get("error_type") or ("topology_mismatch" if not row.get("topology") else "result_shape_error")
        counts[key] = counts.get(key, 0) + 1
    if counts:
        for key, count in sorted(counts.items()):
            lines.append(f"- `{key}`: {count}")
    else:
        lines.append("- none")
    lines += [
        "",
        "## Verdict",
        "",
        "Target: 15/18 strict pass. Minimum: 12/18, no pattern below 2/3, and 0 validation escapes.",
    ]
    if validation_escapes:
        lines.append("Validation escape target failed.")
    elif strict >= 15:
        lines.append("Target passed.")
    elif strict >= 12:
        lines.append("Minimum passed, target missed.")
    else:
        lines.append("Minimum failed.")
    return "\n".join(lines) + "\n"


# ----------------------------------- CLI ------------------------------------ #
async def _main():
    parser = argparse.ArgumentParser(description="Run live PAW pattern eval.")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--out", default=None)
    parser.add_argument("--from-summary", default=None)
    ns = parser.parse_args()

    started = time.strftime("%Y%m%d-%H%M%S")
    if ns.from_summary:
        summary = Path(ns.from_summary)
        out = summary.parent
        rows = json.loads(summary.read_text())
        started = out.name.removeprefix("eval-")
    else:
        out = Path(ns.out) if ns.out else Path("runs") / f"eval-{started}"
        rows = []
        for pattern, prompt in _PATTERNS:
            for index in range(1, ns.runs + 1):
                row = await _eval_one(pattern, prompt, index, out / pattern / str(index), ns.model)
                rows.append(row)
                (out / "summary.json").write_text(json.dumps(_add_example_metrics(rows), indent=2))
                print(json.dumps({k: row.get(k) for k in ["pattern", "index", "strict_pass", "error_type", "error"]}))

    rows = _add_example_metrics(rows)
    text = _report(rows, out, started, ns.model)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.md").write_text(text)
    print(f"report={out / 'report.md'}")


if __name__ == "__main__":
    asyncio.run(_main())
