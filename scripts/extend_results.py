"""Write results_extended.csv: one row per run of results.csv, with the task's node, given and hidden properties.

    .venv/bin/python scripts/extend_results.py                                  # main Albert results folder
    .venv/bin/python scripts/extend_results.py --dir results/airports/v5_ctx/strategy_a_albert_notes_v2

Columns:
  task_id, run_index, variant, model, status,
  g: given properties, JSON list of {property, value, type, element_id}. type = the node label or edge type holding
     the property (Airport, City, Country, ROUTE_TO, PASSENGERS); element_id = its Neo4j id (the node id when it is
     the node itself),
  h: hidden properties, same format, with the true value (always 1 property, on the node itself, in these tasks),
  prediction: JSON {property: predicted value} (null = no answer),
  outcome: correct | wrong | abstained, with the same scoring as score_albert.py (several hidden properties would
     give a JSON list, in the order of h),
  prompt: the prompt sent, "SYSTEM:\\n...\\n\\nUSER:\\n..." (from runs.jsonl).
Reads results.csv and runs.jsonl, and changes neither. Tasks come from tasks/airports/v5_ctx (the 243, which include
the 108)."""
import json, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, "src")
from evaluation import taskset as E

argv = sys.argv[1:]
RESULTS = Path(argv[argv.index("--dir") + 1]) if "--dir" in argv else Path("results/airports/v5_ctx/strategy_a_albert")
TASKS = Path("tasks/airports/v5_ctx")

tasks, truth = E.load_tasks(TASKS / "tasks.csv"), E.load_ground_truth(TASKS / "ground_truth.csv")
r = E.load_results(RESULTS)
r = r[r.task_id.isin(set(tasks.task_id))]
s = E.score_runs(r, tasks, truth)
raw_truth = pd.read_csv(TASKS / "ground_truth.csv", dtype=str).set_index(["task_id", "prop_key"]).value  # as written
key = ["task_id", "model", "variant", "run_index"]

prompts = {}  # last log of each run (a retried run has several)
with open(RESULTS / "runs.jsonl") as fh:
    for line in fh:
        if line.strip():
            x = json.loads(line)
            prompts[tuple(x[k] for k in key)] = f"SYSTEM:\n{x['system']}\n\nUSER:\n{x['user']}"


def decode(v):  # ground_truth.csv values are JSON-encoded ("\"VIJ\"", "136", "1.0")
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return v


def clean(v):
    return None if pd.isna(v) else v


dump = lambda d: json.dumps(d, ensure_ascii=False, default=str)
task = tasks.set_index("task_id")
given = {tid: dump([{"property": p["property_name"], "value": p.get("value"), "type": p["element_type"],
                     "element_id": p.get("element_id", "")} for p in json.loads(g)])
         for tid, g in task.G.items()}
# hidden properties are on the node itself (origin "node"): their element id is the node id
hidden = {tid: dump([{"property": p["property_name"], "value": decode(raw_truth.get((tid, p["prop_key"]))),
                      "type": p["element_type"], "element_id": p.get("element_id", task.node_id[tid])}
                     for p in json.loads(h)])
          for tid, h in task.H.items()}
scored = {k: {"prediction": dump({x.property: clean(x.answer) for x in grp.itertuples()}),
              "outcome": grp.outcome.iloc[0] if len(grp) == 1 else dump(list(grp.outcome))}
          for k, grp in s.groupby(key)}

out = r[key + ["status"]].copy()
keys = list(out[key].itertuples(index=False, name=None))
out["g"] = out.task_id.map(given)
out["h"] = out.task_id.map(hidden)
for c in ["prediction", "outcome"]:
    out[c] = [scored[k][c] if k in scored else "" for k in keys]
out["prompt"] = [prompts.get(k, "") for k in keys]
cols = ["task_id", "run_index", "g", "h", "prediction", "outcome", "variant", "model", "status",
        "prompt"]
dest = RESULTS / "results_extended.csv"
out[cols].to_csv(dest, index=False)
print(f"{len(out)} rows -> {dest}")
