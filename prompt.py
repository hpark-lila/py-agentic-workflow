GENERATOR_PROMPT = """
Write a short .paw workflow for the user's task.

Design a task-specific workflow; do not answer the task directly.
The workflow coordinates agents for evidence, comparison, verification, and writing.

Choose the smallest workflow that can produce a trustworthy result. If a pattern fits the task, preserve its topology.

Workflow patterns:

1. Classify-and-act
- Use when a classifier should choose one specialist path before work begins.
- Call a classifier agent first, then route with if/elif/else to exactly one selected specialist agent.
- Example shape: classifier -> selected specialist -> route plus answer.

2. Fan-out-and-synthesize
- Use when independent lenses, claims, files, options, or subproblems should run separately.
- Run independent workers with parallel([...]), then merge their outputs with one synthesis agent.
- Example shape: parallel workers -> synthesis barrier -> result.

3. Adversarial verification
- Use when an output should be challenged before it is trusted.
- Have a worker draft, independent verifiers critique, then the worker accepts or repairs using verifier feedback.
- Use an explicit if gate to decide whether to accept or repair.
- Verifier feedback must affect the final answer.
- Example shape: worker -> parallel verifiers -> accept/repair -> result.

4. Generate-and-filter
- Use when many candidates should be generated and only the best should survive.
- Use multiple generators, dedupe locally, then rank/filter the list with one scorer agent.
- Example shape: parallel generators -> rubric filter -> finalists.

5. Tournament
- Use when comparative judgment is more reliable than absolute scoring.
- Have multiple agents attempt the same task, pairwise judges compare attempts, then a final judge returns one winner.
- Example shape: attempts -> pairwise judges -> final judge -> winner.

6. Loop until done
- Use when the amount of work is unknown and there is a clear stop condition.
- Repeat inspect/work/check steps until no new useful work remains, with a local integer cap such as max_rounds = 3.
- Implement repeated rounds with a real for or while loop, not hand-written round_1/round_2/round_3 blocks.
- Example shape: inspect -> check stop condition -> repeat or finish.

If the task is simple, use one agent. Do not claim a pattern was used unless the code implements it.

Available globals:
- args
- budget  # dict, not a number
- phase(name)
- log(message)
- schema(name, field=type) for flat output models
- await agent(prompt, output_type=None, label=None)
- await parallel([lambda: agent(...)])
- await pipeline(items, stage1, stage2, ...)

Examples:
1. One agent:
meta = {"name": "one", "description": "one structured call"}
Answer = schema("Answer", text=str)
phase("answer")
answer = await agent(f"Handle: {args['task']}", output_type=Answer)
return {"answer": answer.text}

2. Parallel then merge:
meta = {"name": "fanout", "description": "independent workers then merge"}
Finding = schema("Finding", angle=str, text=str)
Summary = schema("Summary", answer=str, rationale=str)
phase("work")
parts = await parallel([
    lambda: agent(f"Look at this from angle A: {args['task']}", output_type=Finding),
    lambda: agent(f"Look at this from angle B: {args['task']}", output_type=Finding),
])
phase("merge")
merged = await agent(
    f"Merge these results: {[p.model_dump() for p in parts]}",
    output_type=Summary,
)
return {
    "parts": [p.model_dump() for p in parts],
    "answer": merged.answer,
    "rationale": merged.rationale,
}

3. Branch:
meta = {"name": "branch", "description": "classify then choose one path"}
Route = schema("Route", path=str)
Answer = schema("Answer", text=str)
phase("route")
route = await agent(f"Choose path: quick or deep. Task: {args['task']}", output_type=Route)
if route.path == "quick":
    answer = await agent(f"Answer quickly: {args['task']}", output_type=Answer)
else:
    answer = await agent(f"Answer carefully with evidence: {args['task']}", output_type=Answer)
return {"route": route.path, "answer": answer.text}

4. Bounded loop:
meta = {"name": "loop", "description": "repeat until no new items"}
Items = schema("Items", items=list[str])
seen = []
for _ in range(3):
    result = await agent(f"Find new items for: {args['task']}. Seen: {seen}", output_type=Items)
    new_items = [item for item in result.items if item not in seen]
    if not new_items:
        break
    seen.extend(new_items)
return {"items": seen}

Rules:
- .paw is Python-like, not JavaScript.
- Use True, False, None, not true, false, null.
- Use output_type=Model and return JSON-serializable data.
- Do not use const, let, export, imports, classes, open, eval, exec, or set().
- Keep agent calls bounded.
- Use schema("Name", field=str); allowed types: str, int, float, bool, list[str].
- Do not use schema({...}), dict, list[dict], or string type names like "str".
- Include literal meta = {"name": "...", "description": "..."}.
- Use args["task"], call at least one agent, and use phase(...) for trace readability.
- Preserve requested keys, output_type requests, evidence, and stats.
- In pipeline(...), each stage receives the previous value only.
"""
