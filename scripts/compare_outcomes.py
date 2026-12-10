"""Compare the outcomes of two results folders (two configs), from their `results_extended.csv`.

    .venv/bin/python scripts/compare_outcomes.py results/airports/v5_ctx/strategy_a_albert \\
        results/airports/v5_ctx/strategy_a_albert_notes_v2
    .venv/bin/python scripts/compare_outcomes.py A B zero zero_cypher_v3   # only these strategies
    .venv/bin/python scripts/compare_outcomes.py A B --all                 # + gemma/deepseek without thinking
    .venv/bin/python scripts/compare_outcomes.py A B --name-a "old definitions" --name-b "new definitions"

Same selection as score_albert.py and compare_results.py: the 108 paper tasks, run 1, the thinking models (--all adds
the 2 without thinking), and only the (model, strategy) pairs present in both folders, on the same tasks.
Outcomes: correct, wrong, abstained, system_stop (run cut off by the token limit) and failed call (status api_error
or timeout, shown apart from the real abstentions).

Prints 2 tables, one row per model x strategy:
- the count of each outcome in A and in B, and the difference (B - A);
- how the outcome changed from A to B on each task: kept correct, gained (became correct), lost (was correct),
  other changes, unchanged.
Writes the figure `<B>/figures/compare_outcomes_<A name>.png`: share of each outcome, A bar above B bar, per
strategy, one panel per model. Re-run extend_results.py on both folders first after new runs."""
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
# Outcome categories, in stacking order, with the default categorical palette slots 1-5 (same as plot_results.py).
CATS = ["correct", "wrong", "abstained", "system_stop", "failed call"]
COLORS = dict(zip(CATS, ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]))
INK, INK2, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"

task_ids = set(pd.read_csv(TASKS, usecols=["task_id"]).task_id)


def load(folder):
    d = pd.read_csv(folder / "results_extended.csv", usecols=KEY + ["run_index", "outcome", "status"])
    d = d[d.task_id.isin(task_ids) & (d.run_index == 1) & d.model.isin(MODELS)]
    if STRATEGIES:
        d = d[d.strategy.isin(STRATEGIES)]
    d = d.drop_duplicates(KEY, keep="last")
    d["cat"] = np.where(d.status.isin(["api_error", "timeout"]), "failed call", d.outcome)
    return d[KEY + ["cat"]]


m = load(A).merge(load(B), on=KEY, suffixes=("_A", "_B"))
if m.empty:
    sys.exit("Nothing in common between the 2 folders for these models / strategies.")
m["model"] = m.model.str.replace("albert-", "")
models = [x.replace("albert-", "") for x in MODELS if x.replace("albert-", "") in set(m.model)]
strategies = sorted(m.strategy.unique(), key=lambda s: (s != BASELINE, s))

# Table 1: outcome counts in A and B, and B - A.
counts = {s: m.groupby(["model", "strategy"])[f"cat_{s}"].value_counts().unstack(fill_value=0)
          .reindex(columns=CATS, fill_value=0) for s in "AB"}
t1 = pd.concat({NAME_A: counts["A"], NAME_B: counts["B"], f"{NAME_B} - {NAME_A}": counts["B"] - counts["A"]}, axis=1).rename_axis(columns=[None, None])
t1 = t1.reindex(pd.MultiIndex.from_product([models, strategies]).intersection(t1.index, sort=False))
pd.set_option("display.width", 250)
print(f"A = {NAME_A} ({A})\nB = {NAME_B} ({B})\n\nOutcome counts:")
print(t1.to_string())


# Table 2: what happened to each task from A to B.
def change(r):
    a, b = r.cat_A, r.cat_B
    if a == "correct" and b == "correct":
        return "kept correct"
    if b == "correct":
        return "gained"
    if a == "correct":
        return "lost"
    return "unchanged" if a == b else "other change"


m["change"] = m.apply(change, axis=1)
t2 = (m.groupby(["model", "strategy"]).change.value_counts().unstack(fill_value=0)
      .reindex(columns=["kept correct", "gained", "lost", "other change", "unchanged"], fill_value=0).rename_axis(columns=None))
t2 = t2.reindex(pd.MultiIndex.from_product([models, strategies]).intersection(t2.index, sort=False))
print(f"\nPer task, from {NAME_A} to {NAME_B} (gained = became correct, lost = was correct):")
print(t2.to_string())

# Figure: share of each outcome, A bar above B bar, per strategy, one panel per model.
y = np.arange(len(strategies))
fig, axes = plt.subplots(1, len(models), figsize=(4.6 * len(models), 0.75 * len(strategies) + 1.8), sharey=True,
                         squeeze=False)
for ax, model in zip(axes[0], models):
    mm = m[m.model == model]
    for k, s in enumerate("AB"):
        yk = y - 0.2 + 0.4 * k
        share = (pd.crosstab(mm.strategy, mm[f"cat_{s}"], normalize="index")
                 .reindex(index=strategies, columns=CATS).fillna(0))
        present = mm.groupby("strategy").size().reindex(strategies).notna().to_numpy()
        left = np.zeros(len(strategies))
        for cat in CATS:
            v = np.where(present, share[cat].to_numpy(), np.nan)
            ax.barh(yk, v, left=left, height=0.38, color=COLORS[cat], edgecolor="white", linewidth=1.5)
            for yi, l, vi in zip(yk, left, v):
                if vi >= 0.08:
                    ax.text(l + vi / 2, yi, f"{vi:.0%}", ha="center", va="center", fontsize=6.5, color="white")
            left += np.nan_to_num(v)
        # The name of A / B just left of each bar (x in axes coordinates, y in data).
        tr = mtransforms.blended_transform_factory(ax.transAxes, ax.transData)
        for yi, p in zip(yk, present):
            if p:
                ax.text(-0.01, yi, NAME_A if s == "A" else NAME_B, transform=tr, ha="right", va="center", fontsize=7, color=INK2)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1))
    ax.set_title(model, fontsize=10, color=INK, loc="left")
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(INK2)
    ax.tick_params(colors=INK2, length=0, labelsize=9)
    ax.tick_params(axis="y", pad=6 + 4.2 * max(len(NAME_A), len(NAME_B)))   # room for the A / B names
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
axes[0][0].set_yticks(y, strategies)
axes[0][0].invert_yaxis()
cats = [c for c in CATS if c in set(m.cat_A) | set(m.cat_B)]
handles = [matplotlib.patches.Patch(color=COLORS[c], label=c) for c in cats]
fig.legend(handles=handles, loc="lower center", ncol=len(cats), frameon=False, fontsize=9)
fig.suptitle(f"Outcomes per strategy, {NAME_A} vs {NAME_B} ({m.task_id.nunique()} tasks, run 1). "
             "Failed call = api_error or timeout", fontsize=10, color=INK, x=0.01, ha="left")
fig.tight_layout(rect=(0, 0.06, 1, 0.985))
out = B / "figures"
out.mkdir(exist_ok=True)
fig.savefig(out / f"compare_outcomes_{A.name}.png", dpi=600)
fig.savefig(out / f"compare_outcomes_{A.name}.svg")   # vector: sharp in slides
print(f"\nWrote {out / f'compare_outcomes_{A.name}.png'} (+ .svg)")
