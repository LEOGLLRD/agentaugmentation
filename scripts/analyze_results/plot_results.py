"""Plot the results from `results_extended.csv` (made by extend_results.py).

    .venv/bin/python scripts/analyze_results/plot_results.py  # every strategy, main results folder
    .venv/bin/python scripts/analyze_results/plot_results.py zero zero_cypher_v3 zero_lines_v3  # only these strategies
    .venv/bin/python scripts/analyze_results/plot_results.py --dir results/airports/v5_ctx/strategy_a_albert_notes_v2
    .venv/bin/python scripts/analyze_results/plot_results.py --all  # + models without thinking
    .venv/bin/python scripts/analyze_results/plot_results.py --dir FOLDER --split 5  # diff <= 5 and diff > 5 apart
    .venv/bin/python scripts/analyze_results/plot_results.py --dir FOLDER --split 0,3,6  # <= 0, 0 to 3, 3 to 6, > 6
    .venv/bin/python scripts/analyze_results/plot_results.py --dir FOLDER --split each  # one group per value of diff

Only run 1 is used. In a folder with paper tasks, the selection is the same as in score_albert.py: the 108 tasks and
the thinking models (--all adds the 2 without thinking). In a folder with other tasks: all its tasks.

Writes in `<dir>/figures/` (.png + .svg):
- f1: F1 and precision per strategy (2 bars), one panel per model. The dashed / dotted lines are the model's F1 /
  precision on the baseline: `zero`, or `zero_v0` in the folders without `zero`. Same formulas as score_albert.py, so
  the numbers match its table. The F1 label gives the share of failed calls, and "all calls failed" replaces the bars
  when there is nothing to score.
- outcomes: share of each outcome per strategy, one panel per model. Failed calls (status `api_error` or `timeout`)
  are shown apart from the real abstentions.

With --split (one value or several, separated by commas), the tasks are grouped by their `diff`; a task equal to a
value goes in the group below it. `--split each` makes one group per exact value instead, for the task sets with a few
values set by hand (easy / medium / hard). Each group has its own 2 figures (f1_diff_le5, f1_diff_gt5, f1_diff_0to3...,
or f1_diff_0, f1_diff_5... with `each`), plus:
- overview_diff: share of each outcome per model, one panel per group, all strategies together.
A group without any correct answer has no f1 figure (all 0). Tasks without a diff are left out of the split figures
(their number is printed).

Re-run extend_results.py first after new runs: this script reads only the extended file."""
import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import matplotlib
matplotlib.use("Agg")   # write files, no window
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import PercentFormatter

DEFAULT_FOLDER = Path("results/airports/v5_ctx/strategy_a_albert")
PAPER_TASKS = Path("tasks/airports/v5_ctx_resampled108/tasks.csv")

# Models in panel order. Models that are in none of these lists (other providers) are added after them.
THINKING_MODELS = ["albert-gpt-oss-120b", "albert-gemma4-31b-think-low", "albert-deepseek-v4-flash-think-low"]
NO_THINKING_MODELS = ["albert-gemma4-31b", "albert-deepseek-v4-flash"]   # only with --all
FIRST_TEST_MODELS = ["albert-gemma4-31b-think", "albert-deepseek-v4-flash-think"]   # never drawn

# Outcomes in stacking order. This light green / dark red pair stays readable for colorblind people.
OUTCOME_COLORS = {"correct": "#2bb673", "wrong": "#c62828", "abstained": "#257de0", "system_stop": "#f2a600",
                  "failed call": "#ee7fac"}
OUTCOMES = list(OUTCOME_COLORS)
# The 2 bars of the f1 figure: (name, color, style of the baseline line).
MEASURES = [("F1", "#257de0", "--"), ("precision", "#f47230", ":")]

TEXT, LIGHT_TEXT, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
MIN_SHARE_FOR_LABEL = 0.08   # no percentage written in the segments smaller than this


@dataclass
class Layout:
    """What is common to all the figures of one call: where to write, and the order of the panels and rows."""
    folder: Path
    models: list       # one panel per model
    strategies: list   # one row per strategy, the baseline first
    baseline: str

    @property
    def rows(self):
        return np.arange(len(self.strategies))

    @property
    def height(self):
        return 0.45 * len(self.strategies) + 1.8


# --- Options and data ---
def split_values(text):
    """'0,3,6' -> [0.0, 3.0, 6.0]. 'each' (one group per value of diff) is kept as it is."""
    if text == "each":
        return text
    try:
        return sorted({float(value) for value in text.split(",")})
    except ValueError:
        raise argparse.ArgumentTypeError("'each', or values separated by commas, e.g. 5 or 0,3,6") from None


def read_options():
    parser = argparse.ArgumentParser(description="Plot the results from results_extended.csv (details: docstring).")
    parser.add_argument("strategies", nargs="*", help="strategies to draw (default: all)")
    parser.add_argument("--dir", type=Path, default=DEFAULT_FOLDER, help="results folder")
    parser.add_argument("--all", action="store_true", help="add gemma and deepseek without thinking")
    parser.add_argument("--split", type=split_values, default=[],
                        help="values of diff where the tasks are split, or 'each': one group per value")
    return parser.parse_intermixed_args()   # strategies can be before and after the options


def models_to_draw(found, with_no_thinking):
    """The models to draw among the ones found, in panel order."""
    found = set(found)
    other_models = sorted(found - {*THINKING_MODELS, *NO_THINKING_MODELS, *FIRST_TEST_MODELS})
    models = THINKING_MODELS + (NO_THINKING_MODELS if with_no_thinking else []) + other_models
    return [model for model in models if model in found]


def baseline_first(found):
    """(baseline, strategies in row order): the baseline first, then the others by name."""
    baseline = "zero" if "zero" in set(found) else "zero_v0"
    return baseline, sorted(set(found), key=lambda strategy: (strategy != baseline, strategy))


def load_runs(options):
    """(runs to draw, models in panel order). The runs get a column `category`: the outcome, or "failed call"."""
    path = options.dir / "results_extended.csv"
    columns = ["task_id", "run_index", "diff", "outcome", "strategy", "model", "status"]
    runs = pd.read_csv(path, usecols=lambda column: column in columns)
    if options.split and "diff" not in runs:
        sys.exit(f"No diff column in {path}: run extend_results.py on this folder first.")

    # Folder with paper tasks: keep only the 108. Another task set (easy_hard_20...): keep all its tasks.
    paper_tasks = set(pd.read_csv(PAPER_TASKS, usecols=["task_id"]).task_id)
    is_paper_task = runs.task_id.isin(paper_tasks)
    if is_paper_task.any():
        runs = runs[is_paper_task]

    models = models_to_draw(runs.model, options.all)
    runs = runs[(runs.run_index == 1) & runs.model.isin(models)]
    if options.strategies:
        runs = runs[runs.strategy.isin(options.strategies)]
    if runs.empty:
        sys.exit(f"No rows left in {path} for these models / strategies.")

    is_failed = runs.status.isin(["api_error", "timeout"])
    runs = runs.assign(category=np.where(is_failed, "failed call", runs.outcome))
    return runs, [model for model in models if model in set(runs.model)]


def make_layout(folder, runs, models):
    baseline, strategies = baseline_first(runs.strategy)
    return Layout(folder / "figures", models, strategies, baseline)


def groups_per_value(runs):
    """[(file suffix, title, runs)], one per exact value of diff."""
    return [(f"{value:g}", f"diff = {value:g}", group) for value, group in runs.groupby("diff")]


def groups_between(runs, values):
    """[(file suffix, title, runs)], one per group: <= first value, between two values, > last value."""
    limits = [-np.inf, *values, np.inf]
    groups = []
    for low, high in zip(limits, limits[1:]):
        if low == -np.inf:
            suffix, title = f"le{high:g}", f"diff ≤ {high:g}"
        elif high == np.inf:
            suffix, title = f"gt{low:g}", f"diff > {low:g}"
        else:
            suffix, title = f"{low:g}to{high:g}", f"{low:g} < diff ≤ {high:g}"

        groups.append((suffix, title, runs[(runs["diff"] > low) & (runs["diff"] <= high)]))
    return groups


def split_by_diff(runs, split):
    """[(file suffix, title, runs)] for the groups that have tasks. split = the value of --split."""
    groups = []
    for suffix, title, group in groups_per_value(runs) if split == "each" else groups_between(runs, split):
        print(f"{title}: {group.task_id.nunique()} tasks" + (", no figure" if group.empty else ""))
        if not group.empty:
            groups.append((f"_diff_{suffix}", title, group))

    without_diff = runs[runs["diff"].isna()]
    if not without_diff.empty:
        print(f"no diff: {without_diff.task_id.nunique()} tasks, left out")
    return groups


def f1_and_precision(runs):
    """F1 and precision of some runs, with c = correct, w = wrong, a = the rest (abstained, system_stop and failed
    calls). F1 = 2c / (2c + 2w + a). Precision = c / (c + w), NaN when nothing was answered."""
    correct = (runs.outcome == "correct").sum()
    wrong = (runs.outcome == "wrong").sum()
    no_answer = len(runs) - correct - wrong
    f1 = 2 * correct / (2 * correct + 2 * wrong + no_answer)
    precision = correct / (correct + wrong) if correct + wrong else np.nan
    return f1, precision


# --- Drawing helpers ---
def style_axis(ax, title):
    ax.set_title(title, fontsize=10, color=TEXT, loc="left")
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(LIGHT_TEXT)
    ax.tick_params(colors=LIGHT_TEXT, length=0, labelsize=9)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def label_rows(ax, positions, names):
    """Names of the rows, the first one at the top. The panels share their y axis: to call on the first one only."""
    ax.set_yticks(positions, names)
    ax.invert_yaxis()


def draw_outcome_bars(ax, shares, outcomes, fontsize, positions=None, height=0.6, gap=2):
    """One stacked bar per row of `shares` (one column per outcome), with the percentages inside. A row of NaN has no
    bar. gap = width of the white line around the segments."""
    if positions is None:
        positions = np.arange(len(shares))
    left = np.zeros(len(shares))   # where the next segment starts, for each bar
    for outcome in outcomes:
        widths = shares[outcome].to_numpy()
        ax.barh(positions, widths, left=left, height=height, color=OUTCOME_COLORS[outcome], edgecolor="white",
                linewidth=gap)
        for position, start, width in zip(positions, left, widths):
            if width >= MIN_SHARE_FOR_LABEL:
                ax.text(start + width / 2, position, f"{width:.0%}", ha="center", va="center", fontsize=fontsize,
                        color="white")
        left += np.nan_to_num(widths)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(PercentFormatter(1))


def outcomes_present(runs):
    """The outcomes found in these runs, in stacking order (the legend shows only these)."""
    return [outcome for outcome in OUTCOMES if outcome in set(runs.category)]


def finish_figure(fig, path, title, legend, legend_columns, bottom):
    """Add the title and the legend, then write the .png and the .svg. bottom = share of the height kept for the
    legend."""
    fig.legend(handles=legend, loc="lower center", ncol=legend_columns, frameon=False, fontsize=9)
    fig.suptitle(title, fontsize=10, color=TEXT, x=0.01, ha="left")
    fig.tight_layout(rect=(0, bottom, 1, 1))
    fig.savefig(f"{path}.png", dpi=400)
    fig.savefig(f"{path}.svg")   # vector: sharp in slides
    plt.close(fig)


def outcome_legend(outcomes):
    return [Patch(color=OUTCOME_COLORS[outcome], label=outcome) for outcome in outcomes]


def short_name(model):
    return model.replace("albert-", "")


# --- Figures ---
def draw_f1_panel(ax, runs, layout):
    """The panel of one model in the f1 figure. Returns its highest value."""
    by_strategy = runs.groupby("strategy")
    scores = {strategy: f1_and_precision(group) for strategy, group in by_strategy}
    failed_share = by_strategy.category.apply(lambda category: (category == "failed call").mean())
    failed_share = failed_share.reindex(layout.strategies).to_numpy()

    # One line per strategy, one column per measure. NaN = no bar: no run, or every call failed (not a real F1 of 0).
    values = np.array([scores.get(strategy, (np.nan, np.nan)) for strategy in layout.strategies], dtype=float)
    values[failed_share == 1] = np.nan

    for column, (measure, color, line_style) in enumerate(MEASURES):
        positions = layout.rows - 0.18 + 0.36 * column   # F1 just above the middle of the row, precision just below
        ax.barh(positions, values[:, column], height=0.36, color=color, edgecolor="white", linewidth=2)
        for position, value, failed in zip(positions, values[:, column], failed_share):
            if np.isnan(value):
                continue
            label = f"{value:.3f}"
            if measure == "F1" and failed > 0:
                label += f"  ({failed:.0%} failed)"
            ax.text(value + 0.01, position, label, va="center", fontsize=7, color=TEXT,
                    bbox=dict(facecolor="white", edgecolor="none", pad=0.5))
        if layout.baseline in scores:
            ax.axvline(scores[layout.baseline][column], color=color, linestyle=line_style, linewidth=1)

    for position, failed in zip(layout.rows, failed_share):
        if failed == 1:
            ax.text(0.01, position, "all calls failed", va="center", fontsize=8, color=LIGHT_TEXT)
    return np.nanmax(values)


def plot_f1(runs, layout, suffix="", group_title=""):
    """F1 and precision per strategy (2 bars), one panel per model."""
    count = len(layout.models)
    fig, axes = plt.subplots(1, count, figsize=(4.6 * count, layout.height), sharey=True, squeeze=False)
    axes = axes[0]

    highest = 0
    for ax, model in zip(axes, layout.models):
        highest = max(highest, draw_f1_panel(ax, runs[runs.model == model], layout))
        style_axis(ax, short_name(model))
    for ax in axes:   # same scale everywhere, with some space for the labels
        ax.set_xlim(0, min(highest + 0.2, 1.05))
    label_rows(axes[0], layout.rows, layout.strategies)

    legend = [Patch(color=color, label=measure) for measure, color, _ in MEASURES]
    if layout.baseline in layout.strategies:
        legend += [Line2D([], [], color=color, linestyle=line_style, label=f"{measure} on {layout.baseline}")
                   for measure, color, line_style in MEASURES]
    title = f"F1 and precision per strategy ({runs.task_id.nunique()} tasks, run 1{group_title})"
    finish_figure(fig, layout.folder / f"f1{suffix}", title, legend, legend_columns=4, bottom=0.06)


def plot_outcomes(runs, layout, suffix="", group_title=""):
    """Share of each outcome per strategy, one panel per model."""
    count = len(layout.models)
    fig, axes = plt.subplots(1, count, figsize=(4.2 * count, layout.height), sharey=True, squeeze=False)
    axes = axes[0]

    for ax, model in zip(axes, layout.models):
        model_runs = runs[runs.model == model]
        shares = pd.crosstab(model_runs.strategy, model_runs.category, normalize="index")
        shares = shares.reindex(index=layout.strategies, columns=OUTCOMES, fill_value=0)
        draw_outcome_bars(ax, shares, OUTCOMES, fontsize=7)
        style_axis(ax, short_name(model))
    label_rows(axes[0], layout.rows, layout.strategies)

    present = outcomes_present(runs)
    title = (f"Outcomes per strategy ({runs.task_id.nunique()} tasks, run 1{group_title}). "
             "Failed call = api_error or timeout")
    finish_figure(fig, layout.folder / f"outcomes{suffix}", title, outcome_legend(present), len(present), bottom=0.07)


def plot_overview(groups, layout):
    """Share of each outcome per model, one panel per group of diff, all strategies together."""
    figure_size = (4.2 * len(groups) + 1.4, 0.55 * len(layout.models) + 1.7)
    fig, axes = plt.subplots(1, len(groups), figsize=figure_size, sharey=True, squeeze=False)
    axes = axes[0]

    present = outcomes_present(pd.concat([group for _, _, group in groups]))
    for ax, (_, group_title, group) in zip(axes, groups):
        shares = pd.crosstab(group.model, group.category, normalize="index")
        shares = shares.reindex(index=layout.models, columns=OUTCOMES, fill_value=0)
        draw_outcome_bars(ax, shares, present, fontsize=8)
        style_axis(ax, f"{group_title} ({group.task_id.nunique()} tasks)")
    label_rows(axes[0], np.arange(len(layout.models)), [short_name(model) for model in layout.models])

    title = f"Outcomes per model and difficulty ({len(layout.strategies)} strategies together, run 1)"
    finish_figure(fig, layout.folder / "overview_diff", title, outcome_legend(present), len(present), bottom=0.1)


def plot_split_figures(runs, layout, split):
    """The figures of each group of diff, then the overview. Returns the names of the files."""
    groups = split_by_diff(runs, split)
    if not groups:
        sys.exit("No task has a diff: nothing to plot.")

    names = []
    for suffix, title, group in groups:
        if (group.outcome == "correct").any():
            plot_f1(group, layout, suffix, f", {title}")
            names.append(f"f1{suffix}")
        else:
            print(f"{title}: no correct answer, every F1 is 0: no f1 figure")
        plot_outcomes(group, layout, suffix, f", {title}")
        names.append(f"outcomes{suffix}")
    plot_overview(groups, layout)
    return names + ["overview_diff"]


def main():
    options = read_options()
    runs, models = load_runs(options)
    layout = make_layout(options.dir, runs, models)
    layout.folder.mkdir(exist_ok=True)

    if options.split:
        names = plot_split_figures(runs, layout, options.split)
    else:
        plot_f1(runs, layout)
        plot_outcomes(runs, layout)
        names = ["f1", "outcomes"]
    print(f"Wrote in {layout.folder} (.png + .svg): {', '.join(names)}")


if __name__ == "__main__":
    main()
