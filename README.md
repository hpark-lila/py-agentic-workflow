# PAW

Pydantic Agent Workflows: prompt in, `.paw` workflow out, trace saved.

PAW is a tiny pythonic implementation of dynamic workflow built on Pydantic AI.
An LLM writes a small workflow program. PAW validates and runs it, then saves the generated script, result, and trace so the workflow can be reused.

<p align="center">
  <img src="assets/paw-flow-demo-960.gif" alt="PAW demo: the LLM writes a workflow, PAW runs it, and saves the trace." width="960">
</p>

## Files

| path | role |
| --- | --- |
| `api.py` | `.paw` API, schema, and tracing. |
| `paw.py` | CLI, generator, and runner. |
| `prompt.py` | Workflow generator prompt. |
| `sandbox.py` | `.paw` validation and async wrapper. |
| `tools.py` | Repo `read`, `ls`, and `grep` tools. |

## Quick Start

Register your `OPENAI_API_KEY` as an environment variable first, then:

```bash
uv sync
uv run python paw.py "Audit this repo from three angles, then synthesize the highest-leverage improvement."
```

On success, this creates:

```text
runs/<timestamp>/
  task.txt
  workflow.paw
  result.json
  trace.jsonl
```

Run an existing workflow:

```bash
uv run python paw.py --workflow examples/02_fanout_and_synthesize.paw \
  "Audit this repo from three angles, then synthesize the highest-leverage improvement."
```

## Six Workflow Patterns

The examples are curated `.paw` reference implementations following
[Claude Code's six dynamic workflow patterns](https://claude.com/blog/a-harness-for-every-task-dynamic-workflows-in-claude-code).

- Diagrams mirror the matching example files.
- Solid arrows show work requests.
- Dotted arrows show rejected paths, discarded outputs, or adversarial feedback.
- Colors stay consistent: blue task, gray agent/data, orange control/merge/filter/judging,
  green result, muted gray rejected/discarded output.

> [!NOTE]
> Mermaid diagrams may be unreadable on mobile. View this README on GitHub web/desktop for diagrams.

### 1. Classify-and-act

Prompt: `Classify this task, route it to the right specialist, then return the route and answer.`

Use a classifier agent to choose one specialist path, then run only that path.

```mermaid
flowchart LR
  T([task]) --> C[classifier]
  C -. not selected .-> A[code specialist]
  C -- selected --> B[research specialist]
  C -. not selected .-> D[writing specialist]
  B --> R([result])

  classDef task fill:#eef2ff,stroke:#4f46e5,stroke-width:2px,color:#111827;
  classDef agent fill:#f8fafc,stroke:#64748b,color:#111827;
  classDef control fill:#fff7ed,stroke:#ea580c,stroke-width:2px,color:#111827;
  classDef result fill:#ecfdf5,stroke:#059669,stroke-width:2px,color:#111827;
  classDef muted fill:#f3f4f6,stroke:#9ca3af,color:#6b7280;
  class T task;
  class C control;
  class B agent;
  class A,D muted;
  class R result;
```

Example: [examples/01_classify_and_act.paw](examples/01_classify_and_act.paw)

### 2. Fan-out-and-synthesize

Prompt: `Audit this repo from three independent angles, then synthesize the highest-leverage improvement.`

Run independent workers, then merge their structured outputs into one answer.

```mermaid
flowchart LR
  T([task]) --> A[product audit]
  T --> B[technical audit]
  T --> C[risk audit]
  A --> S[synthesis barrier]
  B --> S
  C --> S
  S --> R([result])

  classDef task fill:#eef2ff,stroke:#4f46e5,stroke-width:2px,color:#111827;
  classDef agent fill:#f8fafc,stroke:#64748b,color:#111827;
  classDef control fill:#fff7ed,stroke:#ea580c,stroke-width:2px,color:#111827;
  classDef result fill:#ecfdf5,stroke:#059669,stroke-width:2px,color:#111827;
  classDef muted fill:#f3f4f6,stroke:#9ca3af,color:#6b7280;
  class T task;
  class A,B,C agent;
  class S control;
  class R result;
```

Example: [examples/02_fanout_and_synthesize.paw](examples/02_fanout_and_synthesize.paw)

### 3. Adversarial verification

Prompt: `Draft a recommendation, have independent verifiers challenge it, then repair it if needed.`

Generate a candidate answer, then send it to independent verifiers before finalizing.

```mermaid
flowchart LR
  T([task]) --> W[worker draft]
  W --> V1[verifier A]
  W --> V2[verifier B]
  V1 -. critique .-> G
  V2 -. critique .-> G
  W --> G{accepted?}
  G -- yes --> R([result])
  G -- no --> X[worker repair]
  X --> R

  classDef task fill:#eef2ff,stroke:#4f46e5,stroke-width:2px,color:#111827;
  classDef agent fill:#f8fafc,stroke:#64748b,color:#111827;
  classDef control fill:#fff7ed,stroke:#ea580c,stroke-width:2px,color:#111827;
  classDef result fill:#ecfdf5,stroke:#059669,stroke-width:2px,color:#111827;
  classDef muted fill:#f3f4f6,stroke:#9ca3af,color:#6b7280;
  class T task;
  class W,V1,V2,X agent;
  class G control;
  class R result;
```

Example: [examples/03_adversarial_verification.paw](examples/03_adversarial_verification.paw)

### 4. Generate-and-filter

Prompt: `Generate many CLI names, dedupe and score them, then return the best five.`

Generate a broad candidate pool, dedupe it, score it with a rubric, and keep the best.

```mermaid
flowchart LR
  T([task]) --> G1[generator A]
  T --> G2[generator B]
  G1 --> A1[idea]
  G1 --> A2[idea]
  G1 --> A3[idea]
  G2 --> B1[idea]
  G2 --> B2[idea]
  G2 --> B3[idea]
  A1 --> F[filter: rubric + dedupe]
  A2 --> F
  A3 --> F
  B1 --> F
  B2 --> F
  B3 --> F
  F --> R([best five])
  F -. discard .-> X[discarded]

  classDef task fill:#eef2ff,stroke:#4f46e5,stroke-width:2px,color:#111827;
  classDef agent fill:#f8fafc,stroke:#64748b,color:#111827;
  classDef data fill:#f1f5f9,stroke:#94a3b8,color:#111827;
  classDef control fill:#fff7ed,stroke:#ea580c,stroke-width:2px,color:#111827;
  classDef result fill:#ecfdf5,stroke:#059669,stroke-width:2px,color:#111827;
  classDef muted fill:#f3f4f6,stroke:#9ca3af,color:#6b7280;
  class T task;
  class G1,G2 agent;
  class A1,A2,A3,B1,B2,B3 data;
  class F control;
  class R result;
  class X muted;
```

Example: [examples/04_generate_and_filter.paw](examples/04_generate_and_filter.paw)

### 5. Tournament

Prompt: `Have several agents solve the same naming task, judge them pairwise, then return the winner.`

Let several agents compete on the same task, then use pairwise judges and a final judge.

```mermaid
flowchart LR
  T([task]) --> A[attempt A]
  T --> B[attempt B]
  T --> C[attempt C]
  A --> J1[pairwise judge]
  B --> J1
  A --> J2[pairwise judge]
  C --> J2
  B --> J3[pairwise judge]
  C --> J3
  J1 --> F[final judge]
  J2 --> F
  J3 --> F
  F --> R([winner])

  classDef task fill:#eef2ff,stroke:#4f46e5,stroke-width:2px,color:#111827;
  classDef agent fill:#f8fafc,stroke:#64748b,color:#111827;
  classDef control fill:#fff7ed,stroke:#ea580c,stroke-width:2px,color:#111827;
  classDef result fill:#ecfdf5,stroke:#059669,stroke-width:2px,color:#111827;
  classDef muted fill:#f3f4f6,stroke:#9ca3af,color:#6b7280;
  class T task;
  class A,B,C agent;
  class J1,J2,J3,F control;
  class R result;
```

Example: [examples/05_tournament.paw](examples/05_tournament.paw)

### 6. Loop until done

Prompt: `Inspect this repo for issues, keep looping until no new high-signal finding remains.`

Repeat focused agent work until the workflow reaches a concrete stop condition.

```mermaid
flowchart LR
  T([task]) --> I[initial scan]
  I --> L[repeat scan]
  L --> C{new findings?}
  C -- yes, under cap --> L
  C -- no or max rounds --> F[finalize]
  F --> R([result])

  classDef task fill:#eef2ff,stroke:#4f46e5,stroke-width:2px,color:#111827;
  classDef agent fill:#f8fafc,stroke:#64748b,color:#111827;
  classDef control fill:#fff7ed,stroke:#ea580c,stroke-width:2px,color:#111827;
  classDef result fill:#ecfdf5,stroke:#059669,stroke-width:2px,color:#111827;
  classDef muted fill:#f3f4f6,stroke:#9ca3af,color:#6b7280;
  class T task;
  class I,L agent;
  class C,F control;
  class R result;
```

Example: [examples/06_loop_until_done.paw](examples/06_loop_until_done.paw)

## The `.paw` Contract

`.paw` is Python-like workflow code. It is not a normal Python module.

Available globals:

```text
args
budget  # {"model": "...", "max_agents": 16, "max_parallel": 8, "timeout": 120}
phase(name)
log(message)
schema(name, field=type)
await agent(prompt, output_type=None, label=None)
await parallel([lambda: agent(...)])
await pipeline(items, stage1, stage2, ...)
```

PAW asks the model to choose the smallest useful workflow shape from the six
patterns above, or use a single agent when no workflow is needed.

Example:

```python
meta = {"name": "tiny", "description": "one agent call"}

phase("answer")

Answer = schema("Answer", value=int)
answer = await agent("Return the integer 7.", output_type=Answer)

return {"value": answer.value}
```

`schema(...)` accepts flat Python field types: `str`, `int`, `float`, `bool`,
and `list[str]`. Nested dict outputs are intentionally not part of the `.paw`
surface.

Agent calls, parallelism, and total workflow runtime are capped by small
hard-coded defaults exposed through `budget`.

The runtime blocks imports, dunder access, raw `open`, `eval`, `exec`, and other
ambient Python power. This is a guardrail for model-generated workflow code, not
an OS sandbox for untrusted users.

Agents get local repo tools by default: `read`, `ls`, and `grep`. There is no
shell or write/edit tool in the default runtime.
