"""Write results_extended.csv: one row per run of results.csv, with the task's node, given and hidden properties.

    .venv/bin/python scripts/analyze_results/extend_results.py  # main Albert results folder
    .venv/bin/python scripts/analyze_results/extend_results.py --dir results/airports/v5_ctx/strategy_a_albert_notes_v2
    .venv/bin/python scripts/analyze_results/extend_results.py --dir results/airports/easy_hard_20/<folder> --tasks tasks/airports/easy_hard_20

Columns:
  task_id, run_index, strategy (the prompt id, called variant in results.csv), model, status,
  g_own: given properties of the task's own node (origin "node"), JSON list of {property, value, type, element_id}.
     type = the node label or edge type holding the property (Airport, City, Country, ROUTE_TO, PASSENGERS);
     element_id = its Neo4j id (here the node id),
  g_context: given properties from the context (origin "context": other nodes and edges around it), same format;
     element_id is then the Neo4j id of that other node or edge. [] when there are none,
  h: hidden properties, same format, with the true value (always 1 property, on the node itself, in these tasks),
  diff: difficulty of the task (condDiffMeasure in data/airport new diff.csv). Empty (null) when the task has no value there
     (the measure could not be computed, or the task is not in the file). If the task set has its own `diff` column
     (easy_hard_20: 0 = easy, 10 = hard), that value is used instead,
  prediction: JSON {property: predicted value} (null = no answer),
  outcome: correct | wrong | abstained, with the same scoring as score_albert.py, or system_stop when the run was
     cut off by the token limit (status truncated; score_albert.py counts it as abstained) (several hidden properties would
     give a JSON list, in the order of h),
  prompt: the prompt sent, "SYSTEM:\\n...\\n\\nUSER:\\n..." (from runs.jsonl).
Reads results.csv and runs.jsonl, and changes neither. Tasks come from --tasks, by default tasks/airports/v5_ctx (the
243, which include the 108 and the 50)."""
import json, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, "src")
from evaluation import taskset as E

argv = sys.argv[1:]
RESULTS = Path(argv[argv.index("--dir") + 1]) if "--dir" in argv else Path("results/airports/v5_ctx/strategy_a_albert")
TASKS = Path(argv[argv.index("--tasks") + 1]) if "--tasks" in argv else Path("tasks/airports/v5_ctx")
DIFFICULTY = Path("data/airport new diff.csv")  # taskID, condDiffMeasure, isUnique, error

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
def given(g, origin):
    return dump([{"property": p["property_name"], "value": p.get("value"), "type": p["element_type"],
                  "element_id": p.get("element_id", "")} for p in json.loads(g) if p["origin"] == origin])


g_own = {tid: given(g, "node") for tid, g in task.G.items()}
g_context = {tid: given(g, "context") for tid, g in task.G.items()}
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
out["g_own"] = out.task_id.map(g_own)
out["g_context"] = out.task_id.map(g_context)
out["h"] = out.task_id.map(hidden)
diff = task["diff"] if "diff" in task else pd.read_csv(DIFFICULTY).set_index("taskID").condDiffMeasure
out["diff"] = out.task_id.map(diff)
for c in ["prediction", "outcome"]:
    out[c] = [scored[k][c] if k in scored else "" for k in keys]
out.loc[out.status == "truncated", "outcome"] = "system_stop"  # cut off by max_tokens, not the model's choice
out["prompt"] = [prompts.get(k, "") for k in keys]
out = out.rename(columns={"variant": "strategy"})
cols = ["task_id", "run_index", "g_own", "g_context", "h", "diff", "prediction", "outcome", "strategy", "model",
        "status", "prompt"]
dest = RESULTS / "results_extended.csv"
out[cols].to_csv(dest, index=False)
print(f"{len(out)} rows -> {dest}")
