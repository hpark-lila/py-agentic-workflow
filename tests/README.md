# Tests

## Files

| file | role |
| --- | --- |
| `tests/test_paw.py` | Offline runner, schema, sandbox, and example execution tests. |
| `tests/test_pattern_topology.py` | Offline topology gate for curated examples. |
| `tests/pattern_topology.py` | Shared AST topology checks. |
| `tests/test_minimalism.py` | `AGENTS.md` line-count budget gate. |
| `tests/test_live_api.py` | Small real API loop gate. |
| `tests/test_live_patterns.py` | Expensive 6-pattern live generation gate. |

## Offline Checks

```bash
uv run pytest
wc -l paw.py api.py prompt.py sandbox.py tools.py
```

`tests/test_pattern_topology.py` is the strict pattern gate. It checks that each
example implements the expected topology, not just the right name:

```text
Classify-and-act          classifier -> explicit route branch -> one specialist
Fan-out-and-synthesize    parallel workers -> synthesis
Adversarial verification  worker draft -> verifiers -> accept-or-repair gate
Generate-and-filter       multiple generators -> dedupe/score/filter
Tournament                attempts -> pairwise judges -> final judge
Loop until done           bounded loop -> stop condition
```

## Live API Gate

```bash
export OPENAI_API_KEY=...
PAW_LIVE=1 uv run pytest tests/test_live_api.py -q
```

The live test spends real API calls. It strictly verifies the full loop:
generate `.paw` with Pydantic AI, run exactly one traced agent call with
Pydantic AI, and write `workflow.paw`, `trace.jsonl`, and `result.json`.

Pattern-generation eval should use the README prompts and the same topology
criteria above. Target: 15/18 passes across three live generations per pattern.
Minimum acceptable: 12/18, with no pattern below 2/3.

```bash
export OPENAI_API_KEY=...
uv run python scripts/eval_live_patterns.py --runs 3
```
