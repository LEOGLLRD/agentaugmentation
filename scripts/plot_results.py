"""Plot the results from `results_extended.csv` (made by scripts/extend_results.py).

    .venv/bin/python scripts/plot_results.py                                    # every strategy, main results folder
    .venv/bin/python scripts/plot_results.py zero zero_cypher_v3 zero_lines_v3  # only these strategies
    .venv/bin/python scripts/plot_results.py --dir results/airports/v5_ctx/strategy_a_albert_notes_v2
    .venv/bin/python scripts/plot_results.py --all      # + gemma/deepseek without thinking

Same selection as score_albert.py: the 108 paper tasks, run 1, the thinking models (--all adds the 2 without
thinking). Writes 2 PNG files in `<dir>/figures/`:
- f1.png: F1 and precision per strategy (2 bars), one panel per model. The dashed / dotted lines are the model's
  F1 / precision on `zero`. The F1 is 2c / (2c + 2w + a), with `system_stop` and failed calls counted as abstained,
  and the precision is c / (c + w), as in score_albert.py, so the numbers match its table. The F1 label gives the
  share of failed calls, and "all calls failed" replaces the bars when there is nothing to score.
- outcomes.png: share of each outcome per strategy, one panel per model. Failed calls (status `api_error` or
  `timeout`) are shown apart from the real abstentions.
Re-run extend_results.py first after new runs: this script reads only the extended file."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

argv = sys.argv[1:]
RESULTS = Path("results/airports/v5_ctx/strategy_a_albert")
if "--dir" in argv:
    i = argv.index("--dir")
    RESULTS = Path(argv[i + 1])
    del argv[i:i + 2]
STRATEGIES = [a for a in argv if a != "--all"]
BASELINE = "zero"
MODELS = ["albert-gpt-oss-120b", "albert-gemma4-31b-think-low", "albert-deepseek-v4-flash-think-low"]
if "--all" in argv:
    MODELS += ["albert-gemma4-31b", "albert-deepseek-v4-flash"]
TASKS = Path("tasks/airports/v5_ctx_resampled108/tasks.csv")

# Outcome categories, in stacking order, with the default categorical palette slots 1-5 (fixed order).
CATS = ["correct", "wrong", "abstained", "system_stop", "failed call"]
COLORS = dict(zip(CATS, ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]))
BAR = "#257de0"
INK, INK2, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"

d = pd.read_csv(RESULTS / "results_extended.csv", usecols=["task_id", "run_index", "outcome", "strategy", "model",
                                                             "status"])
task_ids = set(pd.read_csv(TASKS, usecols=["task_id"]).task_id)
d = d[d.task_id.isin(task_ids) & (d.run_index == 1) & d.model.isin(MODELS)]
if STRATEGIES:
    d = d[d.strategy.isin(STRATEGIES)]
if d.empty:
    sys.exit(f"No rows left in {RESULTS / 'results_extended.csv'} for these models / strategies.")
d = d.assign(cat=np.where(d.status.isin(["api_error", "timeout"]), "failed call", d.outcome))

# Strategy order: zero first, then the others by name.
strategies = sorted(d.strategy.unique(), key=lambda s: (s != BASELINE, s))
models = [m for m in MODELS if m in set(d.model)]


def score(g):
    """F1 and precision for one model x strategy. F1 = 2c / (2c + 2w + a), a = abstained, system_stop and failed
    calls. Precision = c / (c + w): answered tasks only (NaN when nothing was answered)."""
    c, w = (g.outcome == "correct").sum(), (g.outcome == "wrong").sum()
    return 2 * c / max(2 * c + 2 * w + (len(g) - c - w), 1), (c / (c + w) if c + w else np.nan)


def failed_all(m):
    """Strategies where every call failed for model m (no bar drawn)."""
    g = d[d.model == m].groupby("strategy").cat.apply(lambda c: (c == "failed call").all()).reindex(strategies)
    return g.fillna(False).to_numpy(bool)


def style(ax):
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(INK2)
    ax.tick_params(colors=INK2, length=0, labelsize=9)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def short(m):
    return m.replace("albert-", "")


out = RESULTS / "figures"
out.mkdir(exist_ok=True)
y = np.arange(len(strategies))
height = 0.45 * len(strategies) + 1.4

# Figure 1: F1 and precision per strategy, one panel per model (2 bars per strategy).
MEASURES = [("F1", "#257de0", "--"), ("precision", "#f47230", ":")]   # categorical slots 1-2
fig, axes = plt.subplots(1, len(models), figsize=(4.6 * len(models), height + 0.4), sharey=True, squeeze=False)
xmax = 0
for ax, m in zip(axes[0], models):
    rows = {s: score(g) for s, g in d[d.model == m].groupby("strategy")}
    vals = np.array([rows.get(s, (np.nan, np.nan)) for s in strategies], dtype=float)
    vals[failed_all(m)] = np.nan
    failed = (d[d.model == m].groupby("strategy").cat.apply(lambda c: (c == "failed call").mean())
              .reindex(strategies))
    for k, (name, color, ls) in enumerate(MEASURES):
        yk = y - 0.18 + 0.36 * k
        ax.barh(yk, vals[:, k], height=0.36, color=color, edgecolor="white", linewidth=2)
        for yi, v, fl in zip(yk, vals[:, k], failed):
            if np.isnan(v):
                continue
            label = f"{v:.3f}" + (f"  ({fl:.0%} failed)" if k == 0 and fl > 0 else "")
            ax.text(v + 0.01, yi, label, va="center", fontsize=7, color=INK,
                    bbox=dict(facecolor="white", edgecolor="none", pad=0.5))
        if BASELINE in rows:
            ax.axvline(rows[BASELINE][k], color=color, linestyle=ls, linewidth=1)
    for yi, fl in zip(y, failed):
        if fl == 1:   # nothing to score: not a real F1 of 0
            ax.text(0.01, yi, "all calls failed", va="center", fontsize=8, color=INK2)
    xmax = max(xmax, np.nanmax(vals))
    ax.set_title(short(m), fontsize=10, color=INK, loc="left")
    style(ax)
for ax in axes[0]:
    ax.set_xlim(0, min(xmax + 0.2, 1.05))
axes[0][0].set_yticks(y, strategies)
axes[0][0].invert_yaxis()
handles = [matplotlib.patches.Patch(color=c, label=n) for n, c, _ in MEASURES]
handles += [matplotlib.lines.Line2D([], [], color=c, linestyle=ls, label=f"{n} on {BASELINE}") for n, c, ls in MEASURES]
fig.legend(handles=handles, loc="lower center", ncol=4, frameon=False, fontsize=9)
n_tasks = d.task_id.nunique()
fig.suptitle(f"F1 and precision per strategy ({n_tasks} tasks, run 1)", fontsize=10, color=INK, x=0.01, ha="left")
fig.tight_layout(rect=(0, 0.06, 1, 1))
fig.savefig(out / "f1.png", dpi=400)
fig.savefig(out / "f1.svg")   # vector: sharp in slides
plt.close(fig)

# Figure 2: outcome shares per strategy, one panel per model.
fig, axes = plt.subplots(1, len(models), figsize=(4.2 * len(models), height + 0.4), sharey=True, squeeze=False)
for ax, m in zip(axes[0], models):
    share = (pd.crosstab(d[d.model == m].strategy, d[d.model == m].cat, normalize="index")
             .reindex(index=strategies, columns=CATS, fill_value=0).fillna(0))
    left = np.zeros(len(strategies))
    for cat in CATS:
        v = share[cat].to_numpy()
        ax.barh(y, v, left=left, height=0.6, color=COLORS[cat], edgecolor="white", linewidth=2, label=cat)
        for yi, l, vi in zip(y, left, v):
            if vi >= 0.08:
                ax.text(l + vi / 2, yi, f"{vi:.0%}", ha="center", va="center", fontsize=7, color="white")
        left += v
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1))
    ax.set_title(short(m), fontsize=10, color=INK, loc="left")
    style(ax)
axes[0][0].set_yticks(y, strategies)
axes[0][0].invert_yaxis()
present = [c for c in CATS if c in set(d.cat)]
handles = [matplotlib.patches.Patch(color=COLORS[c], label=c) for c in present]
fig.legend(handles=handles, loc="lower center", ncol=len(present), frameon=False, fontsize=9)
fig.suptitle(f"Outcomes per strategy ({n_tasks} tasks, run 1). Failed call = api_error or timeout", fontsize=10,
             color=INK, x=0.01, ha="left")
fig.tight_layout(rect=(0, 0.07, 1, 1))
fig.savefig(out / "outcomes.png", dpi=400)
fig.savefig(out / "outcomes.svg")
plt.close(fig)

print(f"Wrote {out / 'f1.png'} and {out / 'outcomes.png'} (+ .svg)")
