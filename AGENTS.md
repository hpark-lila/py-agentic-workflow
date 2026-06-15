# AGENTS.md

## Radical Minimalism

PAW stays small enough to read in one sitting. The core surface is intentionally
just the runner, generator prompt, sandbox, and repo tools.

| file | purpose | lines |
| --- | --- | ---: |
| `paw.py` | CLI, generator, runner | 143 |
| `api.py` | `.paw` API, schema, tracing | 166 |
| `prompt.py` | workflow generator prompt | 120 |
| `sandbox.py` | `.paw` policy and async wrapper | 54 |
| `tools.py` | repo read, ls, grep tools | 66 |

Update the table with:

```bash
wc -l paw.py api.py prompt.py sandbox.py tools.py
```

The public artifact is the generated `.paw`, not hidden framework state.

## Verification

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
```
