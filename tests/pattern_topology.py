import ast
from pathlib import Path


# ----------------------------- Pattern Checks ------------------------------- #
def _topology_issues(pattern, source_or_path):
    node = _parse(source_or_path)
    agents = _calls_named(node, "agent")
    labs = _labels(node)
    phase_names = _phases(node)
    issues = []

    if pattern == "01_classify_and_act":
        if len(agents) < 2:
            issues.append("expected classifier and specialist agent calls")
        if not any(isinstance(item, ast.If) for item in ast.walk(node)):
            issues.append("expected explicit route branch")
        if _calls_named(node, "parallel"):
            issues.append("classify-and-act should not fan out")

    elif pattern == "02_fanout_and_synthesize":
        if not _calls_named(node, "parallel"):
            issues.append("expected parallel workers")
        if len(agents) < 3:
            issues.append("expected multiple workers plus synthesis")
        if not any("synth" in phase for phase in phase_names):
            issues.append("expected synthesis phase")

    elif pattern == "03_adversarial_verification":
        if not _calls_named(node, "parallel"):
            issues.append("expected parallel verifiers")
        if not any("verifier" in label for label in labs):
            issues.append("expected verifier agents")
        if not any(part in label for label in labs for part in ["worker", "draft", "drafter", "repair", "reviser"]):
            issues.append("expected worker draft or repair agent")
        if not any(isinstance(item, ast.If) for item in ast.walk(node)):
            issues.append("expected accept-or-repair gate")

    elif pattern == "04_generate_and_filter":
        if not _calls_named(node, "parallel"):
            issues.append("expected parallel generators")
        generator_labels = [label for label in labs if label.startswith("generator") or label.startswith("gen")]
        if len(generator_labels) < 2:
            issues.append("expected at least two generator agents")
        if not any("score" in phase or "filter" in phase for phase in phase_names):
            issues.append("expected score/filter phase")
        if not _has_dedupe_step(node):
            issues.append("expected dedupe step")

    elif pattern == "05_tournament":
        attempt_labels = [label for label in labs if label.startswith(("agent", "attempt", "candidate", "name"))]
        judge_labels = [label for label in labs if label.startswith("judge")]
        if len(attempt_labels) < 3:
            issues.append("expected at least three candidate attempts")
        if len(judge_labels) < 3:
            issues.append("expected pairwise judges")
        if not any(label in {"final-judge", "final_judge", "final_winner"} for label in labs):
            issues.append("expected final judge")

    elif pattern == "06_loop_until_done":
        if not any(isinstance(item, (ast.For, ast.While)) for item in ast.walk(node)):
            issues.append("expected loop")
        has_stop_check = any(isinstance(item, ast.Break) for item in ast.walk(node))
        has_stop_check = has_stop_check or any(
            isinstance(item, ast.While) and not (isinstance(item.test, ast.Constant) and item.test.value is True)
            for item in ast.walk(node)
        )
        if not has_stop_check:
            issues.append("expected stop condition with break")
        if not _has_bounded_loop(node):
            issues.append("expected bounded loop cap")
        if _compares_budget_as_number(node):
            issues.append("budget is a dict; use a local integer loop cap")

    else:
        issues.append(f"unknown pattern: {pattern}")

    return issues


def _assert_topology(pattern, source_or_path):
    issues = _topology_issues(pattern, source_or_path)
    assert issues == []


# ----------------------------- Topology Helpers ----------------------------- #
def _parse(source_or_path):
    if isinstance(source_or_path, (str, Path)) and "\n" not in str(source_or_path):
        path = Path(source_or_path)
        source = path.read_text() if path.exists() else str(source_or_path)
    else:
        source = str(source_or_path)
    return ast.parse(source)


def _calls_named(node, name):
    return [
        call
        for call in ast.walk(node)
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == name
    ]


def _labels(node):
    found = []
    for call in _calls_named(node, "agent"):
        for kw in call.keywords:
            if kw.arg == "label" and isinstance(kw.value, ast.Constant):
                found.append(str(kw.value.value))
    return found


def _phases(node):
    names = []
    for call in _calls_named(node, "phase"):
        if call.args and isinstance(call.args[0], ast.Constant):
            names.append(str(call.args[0].value))
    return names


def _has_name(node, name):
    return any(isinstance(item, ast.Name) and item.id == name for item in ast.walk(node))


def _has_bounded_loop(node):
    for item in ast.walk(node):
        if isinstance(item, ast.For):
            if isinstance(item.iter, ast.Call) and getattr(item.iter.func, "id", None) == "range":
                return True
        if isinstance(item, ast.While):
            if not (isinstance(item.test, ast.Constant) and item.test.value is True):
                return True
    return _has_name(node, "max_rounds") or _has_name(node, "max_iterations")


def _compares_budget_as_number(node):
    for item in ast.walk(node):
        if isinstance(item, ast.Compare):
            values = [item.left, *item.comparators]
            if any(isinstance(value, ast.Name) and value.id == "budget" for value in values):
                return True
    return False


def _has_dedupe_step(node):
    if _has_name(node, "deduped"):
        return True
    return any(
        isinstance(item, ast.Compare) and any(isinstance(op, (ast.In, ast.NotIn)) for op in item.ops)
        for item in ast.walk(node)
    )
