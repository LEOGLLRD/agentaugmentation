"""Score the Albert Strategy A runs on the 108 paper tasks (run 1), with the paper's scoring."""
import sys, numpy as np, pandas as pd
from pathlib import Path
sys.path.insert(0, "src")
from evaluation import taskset as E

BASELINE = "zero"
VARIANTS = sys.argv[1:] or ["zero_cypher", "zero_cypher_v2"]
MODELS = ["albert-gpt-oss-120b", "albert-gemma4-31b-think-low", "albert-deepseek-v4-flash-think-low"]   # thinking ON, effort low

ts = Path("tasks/airports/v5_ctx_resampled108")
tasks, truth = E.load_tasks(ts / "tasks.csv"), E.load_ground_truth(ts / "ground_truth.csv")
r = E.load_results(Path("results/airports/v5_ctx/strategy_a_albert"))
r = r[r.task_id.isin(set(tasks.task_id)) & r.variant.isin([BASELINE] + VARIANTS) & r.model.isin(MODELS)
      & (r.run_index == 1)]
s = E.score_runs(r, tasks, truth)

rows = []
for (m, v), g in s.groupby(["model", "variant"]):
    x = E.metrics(g); lo, hi = E.bootstrap(g, "f1", n=1000)
    rows.append({"model": m.replace("albert-", ""), "prompt": v, "n": x["properties"], "correct": x["correct"],
                 "wrong": x["wrong"], "abst": x["abstained"], "F1": x["f1"], "F1 95%": f"[{lo:.2f}, {hi:.2f}]",
                 "precision": x["precision"], "abst_rate": x["abstention_rate"]})
pd.set_option("display.width", 200); pd.set_option("display.float_format", "{:.3f}".format)
print(pd.DataFrame(rows).to_string(index=False))


def f1(col):
    c, w = (col == "correct").sum(-1), (col == "wrong").sum(-1)
    return 2 * c / np.maximum(2 * c + 2 * w + (col.shape[-1] - c - w), 1)


rng = np.random.default_rng(0)
for other in VARIANTS:
    print(f"\nF1({other}) - F1({BASELINE}), paired bootstrap over the tasks:")
    for m, g in s.groupby("model"):
        piv = g.pivot_table(index="task_id", columns="variant", values="outcome", aggfunc="first")
        z, o = piv[BASELINE].to_numpy(), piv[other].to_numpy()
        idx = rng.integers(0, len(z), (2000, len(z)))
        d = f1(o[idx]) - f1(z[idx])
        print(f"  {m.replace('albert-', ''):20} {f1(o) - f1(z):+.3f}  95% [{np.percentile(d, 2.5):+.3f}, "
              f"{np.percentile(d, 97.5):+.3f}]  P(better)={np.mean(d > 0):.2f}")
