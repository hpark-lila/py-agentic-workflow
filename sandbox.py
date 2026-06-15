"""Restricted Python execution for `.paw` workflow programs.

Policy:
- run workflows with a limited builtins dict
- reject dunder, frame, traceback, and string-format attribute access
- let missing builtins block imports, raw file access, eval/exec, and other
  ambient Python power

This is a guardrail for model-generated workflow code, not an OS sandbox for
hostile users.
"""

import ast
import builtins
import textwrap

# ------------------------------ Sandbox Policy ------------------------------ #
_SAFE_BUILTINS = {
    name: getattr(builtins, name)
    for name in (
        "Exception abs all any bool dict enumerate float int len list max min range round sorted str sum tuple zip"
    ).split()
}

_BANNED_ATTRS = {
    "ag_frame",
    "cr_frame",
    "f_back",
    "f_builtins",
    "f_globals",
    "f_locals",
    "format",
    "format_map",
    "gi_frame",
    "tb_frame",
}


def check_sandbox_policy(source):
    """Reject `.paw` attribute access that can escape the restricted runtime."""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and (node.attr.startswith("__") or node.attr in _BANNED_ATTRS):
            raise SyntaxError(f"attribute is not available in .paw: {node.attr}")


# ---------------------------- Sandbox Execution ----------------------------- #
async def run_paw(source, env):
    """Execute policy-checked `.paw` code with injected globals and safe builtins."""
    check_sandbox_policy(source)
    wrapped = "async def __paw__():\n" + textwrap.indent(source, "    ")
    scope = {"__builtins__": _SAFE_BUILTINS, **env}
    exec(compile(wrapped, "<workflow.paw>", "exec"), scope)
    return await scope["__paw__"]()
