import asyncio
import json
from pathlib import Path

import pytest
from pydantic_ai.models.test import TestModel

import api
import paw
from api import PAW_API, schema
from paw import DEFAULT_MODEL, generate_workflow, run_workflow
from sandbox import check_sandbox_policy
from tools import grep, ls, read


# ------------------------------ Runtime Tests ------------------------------- #
def test_paw_env_exposes_documented_primitives(tmp_path):
    assert PAW_API == (
        "args",
        "budget",
        "phase",
        "log",
        "schema",
        "agent",
        "parallel",
        "pipeline",
    )
    ctx = api.RunContext(args={"task": "demo"}, outdir=tmp_path, agent_fn=None, model=DEFAULT_MODEL, root=".")
    env = api.make_env(ctx)

    assert tuple(env) == PAW_API
    assert "meta" not in env
    readme = Path("README.md").read_text()
    prompt = Path("prompt.py").read_text()
    for name in PAW_API:
        assert name in readme
        assert name in prompt
    assert api.RunContext.__doc__
    assert api.make_env.__doc__
    assert api.schema.__doc__


def test_run_workflow_writes_result_and_trace(tmp_path):
    source = """
meta = {"name": "tiny", "description": "smoke"}

phase("scope")
value = await agent("return seven", output_type=int, label="seven")

return {"value": value, "doubled": value * 2}
"""

    async def fake_agent(prompt, output_type=None, label=None):
        return output_type(7)

    result = asyncio.run(
        run_workflow(
            source,
            {"task": "demo"},
            tmp_path,
            agent_fn=fake_agent,
            model=DEFAULT_MODEL,
        )
    )

    assert result == {"value": 7, "doubled": 14}
    assert json.loads((tmp_path / "result.json").read_text()) == result
    trace = (tmp_path / "trace.jsonl").read_text().splitlines()
    assert json.loads(trace[0])["type"] == "phase"
    assert json.loads(trace[1])["label"] == "seven"
    assert "duration_ms" in json.loads(trace[1])


def test_pipeline_and_helper_functions_execute(tmp_path):
    source = """
meta = {"name": "pipeline", "description": "helper functions and pipeline"}

make_label = lambda item: f"score-{item}"

def _score(item):
    return agent(f"score {item}", output_type=int, label=make_label(item))

phase("pipe")
values = await pipeline([1, 2], _score, lambda value: value + value // 10)

return {"values": values}
"""

    async def fake_agent(prompt, output_type=None, label=None):
        return output_type(int(prompt.rsplit(" ", 1)[1]) * 10)

    result = asyncio.run(
        run_workflow(
            source,
            {"task": "demo"},
            tmp_path,
            agent_fn=fake_agent,
            model=DEFAULT_MODEL,
        )
    )

    assert result == {"values": [11, 22]}


# ------------------------------ Example Tests ------------------------------- #
def test_examples_are_valid_paw():
    for path in Path("examples").glob("*.paw"):
        check_sandbox_policy(path.read_text())


def test_schema_supports_only_flat_python_field_types():
    Candidate = schema("Candidate", name=str, score=int, confidence=float, ok=bool, notes=list[str])

    candidate = Candidate(name="paw", score=5, confidence=0.75, ok=True, notes=["small", "typed"])

    assert candidate.name == "paw"
    assert candidate.score == 5
    assert candidate.confidence == 0.75
    assert candidate.ok is True
    assert candidate.notes == ["small", "typed"]
    with pytest.raises(ValueError, match="schema name"):
        schema({"text": "str"})
    with pytest.raises(ValueError, match="unsupported schema type"):
        schema("Bad", raw=dict)
    with pytest.raises(ValueError, match="unsupported schema type"):
        schema("Bad", items=list[dict])
    with pytest.raises(ValueError, match="unsupported schema type"):
        schema("Bad", text="str")


def test_examples_execute_with_stub_agent(tmp_path):
    async def fake_agent(prompt, output_type=None, label=None):
        if output_type is None:
            return f"ok:{label or prompt[:12]}"
        values = {}
        for name, field in output_type.model_fields.items():
            annotation = field.annotation
            if annotation is bool:
                values[name] = True
            elif annotation is int:
                values[name] = 1
            elif getattr(annotation, "__origin__", None) is list:
                values[name] = ["alpha", "beta"]
            elif name == "path":
                values[name] = "code"
            else:
                values[name] = name
        return output_type(**values)

    for path in Path("examples").glob("*.paw"):
        result = asyncio.run(
            run_workflow(
                path.read_text(),
                {"task": "demo task"},
                tmp_path / path.stem,
                agent_fn=fake_agent,
                model=DEFAULT_MODEL,
            )
        )
        assert result


# ------------------------------ Sandbox Tests ------------------------------- #
@pytest.mark.parametrize(
    ("source", "blocked"),
    [
        ("return args.__class__", "__class__"),
        ('return "{0.__class__}".format(args)', "format"),
        (
            "try:\n    1 / 0\nexcept Exception as exc:\n    return exc.__traceback__.tb_frame.f_globals",
            "f_globals",
        ),
    ],
)
def test_sandbox_policy_blocks_attribute_escape_paths(source, blocked):
    with pytest.raises(SyntaxError, match=blocked):
        check_sandbox_policy(source)


@pytest.mark.parametrize(
    ("source", "error"),
    [
        ('meta = {"name": "x"}\nopen("secret.txt")\nreturn {"ok": False}', NameError),
        ('meta = {"name": "x"}\nreturn set([1])', NameError),
        ('meta = {"name": "x"}\nimport os\nreturn os.getcwd()', ImportError),
    ],
)
def test_restricted_runtime_omits_ambient_python_power(tmp_path, source, error):
    with pytest.raises(error):
        asyncio.run(run_workflow(source, {"task": "demo"}, tmp_path, model=DEFAULT_MODEL))


# ------------------------------- Repair Tests ------------------------------- #
def test_generate_workflow_cleans_and_validates_model_output():
    code = """```python
meta = {"name": "tiny"}
value = await agent("x")
return {"value": value}
```"""

    source = asyncio.run(generate_workflow("demo", TestModel(custom_output_args={"code": code})))

    assert source == ('meta = {"name": "tiny"}\nvalue = await agent("x")\nreturn {"value": value}')


def test_generated_task_repairs_runtime_error(tmp_path, monkeypatch):
    prompts = []

    async def fake_generate(prompt, model):
        prompts.append(prompt)
        if len(prompts) == 1:
            return """
meta = {"name": "bad"}
Bad = schema("Bad", value=str)
phase("bad")
bad = await agent("bad", output_type=Bad)
return {"bad": bad.missing}
"""
        return """
meta = {"name": "good"}
phase("good")
value = await agent("good", output_type=int)
return {"value": value}
"""

    async def fake_agent(prompt, output_type=None, label=None):
        return output_type(7) if output_type is int else output_type(value="x")

    monkeypatch.setattr(paw, "generate_workflow", fake_generate)

    result = asyncio.run(
        paw.run_task(
            "demo task",
            tmp_path,
            DEFAULT_MODEL,
            agent_fn=fake_agent,
        )
    )

    assert result == {"value": 7}
    assert len(prompts) == 2
    assert "failed at runtime with AttributeError" in prompts[1]
    assert (tmp_path / "failed-1.workflow.paw").exists()
    assert (tmp_path / "failed-1.trace.jsonl").exists()


# ------------------------------- Budget Tests ------------------------------- #
def test_agent_budget_is_enforced(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "MAX_AGENTS", 1)
    source = """
meta = {"name": "budget"}
phase("x")
await agent("one")
await agent("two")
return "done"
"""

    async def fake_agent(prompt, output_type=None, label=None):
        return prompt

    with pytest.raises(RuntimeError):
        asyncio.run(
            run_workflow(
                source,
                {"task": "demo"},
                tmp_path,
                agent_fn=fake_agent,
                model=DEFAULT_MODEL,
            )
        )


# -------------------------------- Tool Tests -------------------------------- #
def test_grep_treats_leading_dash_as_a_pattern(tmp_path):
    (tmp_path / "note.txt").write_text("--files\n")

    assert "note.txt" in grep("--files", str(tmp_path))
    assert "ripgrep" not in grep("--version", str(tmp_path)).lower()


def test_repo_tools_fail_softly(tmp_path):
    assert read("missing.txt", str(tmp_path)).startswith("ERROR:")
    assert ls("missing", str(tmp_path))[0].startswith("ERROR:")
