"""Compare two results folders (two configs) from their `results_extended.csv` (made by extend_results.py).

    .venv/bin/python scripts/analyze_results/compare_results.py results/airports/v5_ctx/strategy_a_albert \\
        results/airports/v5_ctx/strategy_a_albert_notes_v2
    .venv/bin/python scripts/analyze_results/compare_results.py A B zero zero_cypher_v3  # only these strategies
    .venv/bin/python scripts/analyze_results/compare_results.py A B --tasks tasks/airports/v5_ctx_resampled50  # only these tasks
    .venv/bin/python scripts/analyze_results/compare_results.py A B --all  # + models without thinking
    .venv/bin/python scripts/analyze_results/compare_results.py A B --name-a old --name-b new  # names shown

Works with any task set: only the (task, model, strategy) that both folders have are compared, on run 1. The strategies
must have the same ids in both folders.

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
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Patch

from compare_common import (SIDES, finish_figure, load_comparison, read_options, style_paired_axis,
                            write_side_names)
from plot_results import LIGHT_TEXT, TEXT, f1_and_precision, label_rows

SIDE_COLORS = {"A": "#257de0", "B": "#f47230"}
COLUMN_OF = {"F1": "F1", "precision": "prec"}   # measure: start of its columns in the table


# --- Table ---
def scores_of(runs, side):
    """F1 and precision of A or B on some paired runs (NaN without any run)."""
    if runs.empty:
        return np.nan, np.nan
    return f1_and_precision(pd.DataFrame({"outcome": runs[f"outcome_{side}"]}))


def compare_one(runs):
    """The row of one model x strategy."""
    both_ok = runs[(runs.status_A == "ok") & (runs.status_B == "ok")]
    f1, precision, f1_ok = {}, {}, {}
    for side in SIDES:
        f1[side], precision[side] = scores_of(runs, side)
        if runs[f"failed_{side}"].all():   # nothing to score there: not a real F1 of 0
            f1[side] = np.nan
        f1_ok[side], _ = scores_of(both_ok, side)
    return {"n": len(runs),
            "F1_A": f1["A"], "F1_B": f1["B"], "diff": f1["B"] - f1["A"],
            "n_ok": len(both_ok), "F1_ok_A": f1_ok["A"], "F1_ok_B": f1_ok["B"], "diff_ok": f1_ok["B"] - f1_ok["A"],
            "prec_A": precision["A"], "prec_B": precision["B"],
            "failed_A": runs.failed_A.mean(), "failed_B": runs.failed_B.mean()}


def comparison_table(comparison):
    """One row per model x strategy, the models by name and the baseline first."""
    groups = dict(list(comparison.runs.groupby(["model", "strategy"])))
    return pd.DataFrame([{"model": model, "strategy": strategy, **compare_one(groups[model, strategy])}
                         for model in sorted(comparison.models) for strategy in comparison.strategies
                         if (model, strategy) in groups])


# --- Figures ---
def bar_label(value, failed, measure):
    """Text next to a bar. failed = share of failed calls."""
    if failed == 1:
        return "all calls failed"
    if np.isnan(value):
        return "no answer"
    if failed > 0 and measure == "F1":   # shown once, not on the precision too
        return f"{value:.3f}  ({failed:.0%} failed)"
    return f"{value:.3f}"


def draw_panel(ax, table, measure, names):
    """One measure for one model: for each strategy, the bar of A above the bar of B. `table` has one line per
    strategy, NaN if the model doesn't have it."""
    rows = np.arange(len(table))
    for side, offset in [("A", -0.18), ("B", 0.18)]:
        positions = rows + offset
        failed = table[f"failed_{side}"].to_numpy(float)
        values = table[f"{COLUMN_OF[measure]}_{side}"].to_numpy(float)
        values = np.where(failed == 1, np.nan, values)
        ax.barh(positions, values, height=0.36, color=SIDE_COLORS[side], edgecolor="white", linewidth=2)

        was_run = ~np.isnan(failed)
        write_side_names(ax, positions[was_run], names[side])
        for position, value, failed_share in zip(positions[was_run], values[was_run], failed[was_run]):
            no_bar = np.isnan(value)
            ax.text(0.01 if no_bar else value + 0.01, position, bar_label(value, failed_share, measure), va="center",
                    fontsize=7, color=LIGHT_TEXT if no_bar else TEXT,
                    bbox=dict(facecolor="white", edgecolor="none", pad=0.5))


def plot_measures(comparison, table, measures, name):
    """One row of panels per measure, one column per model."""
    models, strategies = comparison.models, comparison.strategies
    row_height = 0.55 * len(strategies) + 1.0
    fig, axes = plt.subplots(len(measures), len(models), sharey=True, squeeze=False,
                             figsize=(4.6 * len(models), len(measures) * row_height + 0.8))

    for axes_row, measure in zip(axes, measures):
        column = COLUMN_OF[measure]
        highest = table[[f"{column}_A", f"{column}_B"]].max().max()   # same scale for every model
        highest = 0 if np.isnan(highest) else highest                 # NaN: no answer at all
        for ax, model in zip(axes_row, models):
            model_table = table[table.model == model].set_index("strategy").reindex(strategies)
            draw_panel(ax, model_table, measure, comparison.names)
            style_paired_axis(ax, f"{model}: {measure}", comparison.names)
            ax.set_xlim(0, min(highest + 0.18, 1.05))
            ax.set_xlabel(measure, fontsize=9, color=LIGHT_TEXT)
    label_rows(axes[0][0], np.arange(len(strategies)), strategies)

    what = " and ".join(measures)
    title = f"{what[0].upper()}{what[1:]} per strategy, {comparison.title_end}"
    legend = [Patch(color=SIDE_COLORS[side], label=comparison.names[side]) for side in SIDES]
    # The title and the legend keep the same height in cm, whatever the height of the figure.
    finish_figure(fig, comparison.figure_path(name), title, legend, legend_columns=2, bottom=0.06 / len(measures),
                  top=1 - 0.03 / len(measures))


def main():
    options = read_options("Compare the F1 and precision of 2 results folders (details: docstring).")
    comparison = load_comparison(options)
    comparison.print_header()

    table = comparison_table(comparison)
    pd.set_option("display.width", 250)
    print(table.to_string(index=False, float_format="{:.3f}".format), end="\n\n")

    name = f"compare_{options.folder_a.name}"
    plot_measures(comparison, table, ["F1", "precision"], name)
    plot_measures(comparison, table, ["F1"], f"{name}_f1")
    plot_measures(comparison, table, ["precision"], f"{name}_precision")


if __name__ == "__main__":
    main()
