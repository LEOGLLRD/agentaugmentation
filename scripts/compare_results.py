"""Compare two results folders (two configs) from their `results_extended.csv` (made by scripts/extend_results.py).

    .venv/bin/python scripts/compare_results.py results/airports/v5_ctx/strategy_a_albert \\
        results/airports/v5_ctx/strategy_a_albert_notes_v2
    .venv/bin/python scripts/compare_results.py A B zero zero_cypher_v3   # only these strategies
    .venv/bin/python scripts/compare_results.py A B --all                 # + gemma/deepseek without thinking
    .venv/bin/python scripts/compare_results.py A B --name-a "old definitions" --name-b "new definitions"

Same selection as score_albert.py: the 108 paper tasks, run 1, the thinking models (--all adds the 2 without
thinking). Only the (model, strategy) pairs present in both folders are compared, on the same tasks.

Prints a table, one row per model x strategy:
- F1_A, F1_B, diff (B - A): F1 = 2c / (2c + 2w + a), failed calls and `system_stop` counted as abstained, as in
  score_albert.py (NaN when all calls failed on that side);
- F1_ok_A, F1_ok_B, diff_ok: the same F1 on the tasks where both runs ended with status `ok` only, so failed calls
  (api_error, timeout) on one side don't bias the comparison;
- prec_A, prec_B: precision c / (c + w);
- failed_A, failed_B: share of failed calls (api_error or timeout).
Writes the figure `<B>/figures/compare_<A name>.png`: F1 (top row) and precision (bottom row) of A and B per
strategy, one column per model; and each row alone: `compare_<A name>_f1.png`, `compare_<A name>_precision.png`.
Re-run extend_results.py on both folders first after new runs."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.transforms as mtransforms
import numpy as np
import pandas as pd

argv = [a for a in sys.argv[1:] if a != "--all"]
# --name-a / --name-b TEXT: names shown for A and B in the figure and the output (default: the folder names).
names = {}
for opt in ("--name-a", "--name-b"):
    if opt in argv:
        i = argv.index(opt)
        names[opt] = argv[i + 1]
        del argv[i:i + 2]
if len(argv) < 2:
    sys.exit(__doc__)
A, B = Path(argv[0]), Path(argv[1])
NAME_A, NAME_B = names.get("--name-a", A.name), names.get("--name-b", B.name)
STRATEGIES = argv[2:]
BASELINE = "zero"
MODELS = ["albert-gpt-oss-120b", "albert-gemma4-31b-think-low", "albert-deepseek-v4-flash-think-low"]
if "--all" in sys.argv:
    MODELS += ["albert-gemma4-31b", "albert-deepseek-v4-flash"]
TASKS = Path("tasks/airports/v5_ctx_resampled108/tasks.csv")
KEY = ["task_id", "model", "strategy"]
COLOR_A, COLOR_B = "#257de0", "#f47230"   # categorical slots 1-2
INK, INK2, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"

task_ids = set(pd.read_csv(TASKS, usecols=["task_id"]).task_id)


def load(folder):
    d = pd.read_csv(folder / "results_extended.csv", usecols=KEY + ["run_index", "outcome", "status"])
    d = d[d.task_id.isin(task_ids) & (d.run_index == 1) & d.model.isin(MODELS)]
    if STRATEGIES:
        d = d[d.strategy.isin(STRATEGIES)]
    return d.drop(columns="run_index").drop_duplicates(KEY, keep="last")


# Paired on (task, model, strategy): only what both folders have.
m = load(A).merge(load(B), on=KEY, suffixes=("_A", "_B"))
if m.empty:
    sys.exit("Nothing in common between the 2 folders for these models / strategies.")
for s in "AB":
    m[f"failed_{s}"] = m[f"status_{s}"].isin(["api_error", "timeout"])


def f1(o):
    c, w = (o == "correct").sum(), (o == "wrong").sum()
    return 2 * c / (2 * c + 2 * w + (len(o) - c - w)) if len(o) else np.nan


def prec(o):
    c, w = (o == "correct").sum(), (o == "wrong").sum()
    return c / (c + w) if c + w else np.nan


rows = []
for (model, strat), g in m.groupby(["model", "strategy"]):
    ok = g[(g.status_A == "ok") & (g.status_B == "ok")]
    # All calls failed on one side: nothing to score there (NaN, not an F1 of 0).
    fa, fb = (np.nan if g.failed_A.all() else f1(g.outcome_A)), (np.nan if g.failed_B.all() else f1(g.outcome_B))
    rows.append({"model": model.replace("albert-", ""), "strategy": strat, "n": len(g),
                 "F1_A": fa, "F1_B": fb, "diff": fb - fa,
                 "n_ok": len(ok), "F1_ok_A": f1(ok.outcome_A), "F1_ok_B": f1(ok.outcome_B),
                 "diff_ok": f1(ok.outcome_B) - f1(ok.outcome_A),
                 "prec_A": prec(g.outcome_A), "prec_B": prec(g.outcome_B),
                 "failed_A": g.failed_A.mean(), "failed_B": g.failed_B.mean()})
t = pd.DataFrame(rows)
t["_o"] = t.strategy != BASELINE
t = t.sort_values(["model", "_o", "strategy"]).drop(columns="_o")
print(f"A = {NAME_A} ({A})\nB = {NAME_B} ({B})\n")
pd.set_option("display.width", 250)
print(t.to_string(index=False, float_format="{:.3f}".format))

# Figures: F1 (top row) and precision (bottom row) of A and B per strategy, one column per model; then each row
# alone in its own file.
models = [x.replace("albert-", "") for x in MODELS if x.replace("albert-", "") in set(t.model)]
strategies = sorted(t.strategy.unique(), key=lambda s: (s != BASELINE, s))
y = np.arange(len(strategies))
h = 0.55 * len(strategies) + 1.0
out = B / "figures"
out.mkdir(exist_ok=True)
MEASURES = [("F1", "F1"), ("precision", "prec")]


def draw(measures, name):
    fig, axes = plt.subplots(len(measures), len(models), figsize=(4.6 * len(models), len(measures) * h + 0.8),
                             sharey=True, squeeze=False)
    for row, (measure, col) in enumerate(measures):
        xmax = np.nanmax(t[[f"{col}_A", f"{col}_B"]].to_numpy(float))
        for ax, model in zip(axes[row], models):
            tm = t[t.model == model].set_index("strategy").reindex(strategies)
            for k, (s, color) in enumerate([("A", COLOR_A), ("B", COLOR_B)]):
                yk = y - 0.18 + 0.36 * k
                v = tm[f"{col}_{s}"].to_numpy(float)
                fl = tm[f"failed_{s}"].to_numpy(float)
                v = np.where(fl == 1, np.nan, v)   # all calls failed: nothing to show
                ax.barh(yk, v, height=0.36, color=color, edgecolor="white", linewidth=2)
                # The name of A / B just left of each bar (x in axes coordinates, y in data).
                tr = mtransforms.blended_transform_factory(ax.transAxes, ax.transData)
                for yi, fi in zip(yk, fl):
                    if not np.isnan(fi):
                        ax.text(-0.01, yi, NAME_A if s == "A" else NAME_B, transform=tr, ha="right", va="center",
                                fontsize=7, color=INK2)
                for yi, vi, fi in zip(yk, v, fl):
                    if np.isnan(fi):
                        continue
                    if fi == 1:
                        label = "all calls failed"
                    elif np.isnan(vi):
                        label = "no answer"
                    else:   # failed share only on the F1 row
                        label = f"{vi:.3f}" + (f"  ({fi:.0%} failed)" if fi > 0 and col == "F1" else "")
                    ax.text(0.01 if np.isnan(vi) else vi + 0.01, yi, label, va="center", fontsize=7,
                            color=INK2 if np.isnan(vi) else INK,
                            bbox=dict(facecolor="white", edgecolor="none", pad=0.5))
            ax.set_xlim(0, min(xmax + 0.18, 1.05))
            ax.set_title(f"{model}: {measure}", fontsize=10, color=INK, loc="left")
            for side in ("top", "right", "left"):
                ax.spines[side].set_visible(False)
            ax.spines["bottom"].set_color(INK2)
            ax.tick_params(colors=INK2, length=0, labelsize=9)
            ax.tick_params(axis="y", pad=6 + 4.2 * max(len(NAME_A), len(NAME_B)))   # room for the A / B names
            ax.grid(axis="x", color=GRID, linewidth=0.8)
            ax.set_axisbelow(True)
            ax.set_xlabel(measure, fontsize=9, color=INK2)
    axes[0][0].set_yticks(y, strategies)
    axes[0][0].invert_yaxis()
    handles = [matplotlib.patches.Patch(color=COLOR_A, label=NAME_A),
               matplotlib.patches.Patch(color=COLOR_B, label=NAME_B)]
    leg_h = 0.03 * 2 / len(measures)   # the same legend height, whatever the figure height
    fig.legend(handles=handles, loc="lower center", ncol=2, frameon=False, fontsize=9)
    what = " and ".join(m_ for m_, _ in measures)
    fig.suptitle(f"{what[0].upper() + what[1:]} per strategy, {NAME_A} vs {NAME_B} ({m.task_id.nunique()} tasks, run 1)",
                 fontsize=10, color=INK, x=0.01, ha="left")
    fig.tight_layout(rect=(0, leg_h, 1, 1 - 0.015 * 2 / len(measures)))
    fig.savefig(out / name, dpi=600)
    fig.savefig((out / name).with_suffix(".svg"))   # vector: sharp in slides
    plt.close(fig)
    print(f"Wrote {out / name} (+ .svg)")


print()
draw(MEASURES, f"compare_{A.name}.png")
draw(MEASURES[:1], f"compare_{A.name}_f1.png")
draw(MEASURES[1:], f"compare_{A.name}_precision.png")
