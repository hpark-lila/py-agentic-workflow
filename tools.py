"""Read-only repo tools exposed to Pydantic AI subagents.

Workflow code cannot read files directly. Subagents get these narrow tools
instead: `read`, `ls`, and `grep`, all scoped to a workspace root.
"""

import subprocess
from pathlib import Path


# -------------------------------- Repo Tools -------------------------------- #
def read(path: str, root: str = ".") -> str:
    """Read a UTF-8 text file under the workspace root."""
    try:
        return _inside(Path(root), path).read_text()
    except Exception as exc:
        return f"ERROR: {exc}"


def ls(path: str = ".", root: str = ".") -> list[str]:
    """List files under the workspace root."""
    try:
        return sorted(p.name for p in _inside(Path(root), path).iterdir())
    except Exception as exc:
        return [f"ERROR: {exc}"]


def grep(pattern: str, root: str = ".") -> str:
    """Search the workspace with ripgrep."""
    try:
        proc = subprocess.run(
            ["rg", "-n", "--", pattern, root],
            text=True,
            capture_output=True,
            check=False,
        )
        return (proc.stdout or proc.stderr)[:12000]
    except Exception as exc:
        return f"ERROR: {exc}"


# ------------------------ Pydantic AI Tool Adapters ------------------------- #
def make_tools(root="."):
    """Return Pydantic AI tool callables bound to one workspace root."""

    def read_tool(path: str) -> str:
        """Read a UTF-8 text file under the workspace root."""
        return read(path, root)

    def ls_tool(path: str = ".") -> list[str]:
        """List files under the workspace root."""
        return ls(path, root)

    def grep_tool(pattern: str) -> str:
        """Search the workspace with ripgrep."""
        return grep(pattern, root)

    return [read_tool, ls_tool, grep_tool]


# ----------------------------- Private Helpers ----------------------------- #
def _inside(root, path):
    root = root.resolve()
    path = (root / path).resolve()
    path.relative_to(root)
    return path
