"""Compare the outcomes of two results folders (two configs), from their `results_extended.csv`.

    .venv/bin/python scripts/analyze_results/compare_outcomes.py results/airports/v5_ctx/strategy_a_albert \\
        results/airports/v5_ctx/strategy_a_albert_notes_v2
    .venv/bin/python scripts/analyze_results/compare_outcomes.py A B zero zero_cypher_v3  # only these strategies
    .venv/bin/python scripts/analyze_results/compare_outcomes.py A B --tasks tasks/airports/v5_ctx_resampled50  # only these tasks
    .venv/bin/python scripts/analyze_results/compare_outcomes.py A B --all  # + models without thinking
    .venv/bin/python scripts/analyze_results/compare_outcomes.py A B --name-a old --name-b new  # names shown

Same selection as compare_results.py: any task set, run 1, only the (task, model, strategy) that both folders have.
Outcomes: correct, wrong, abstained, system_stop (run cut off by the token limit) and failed call (status api_error
or timeout, shown apart from the real abstentions).

Prints 2 tables, one row per model x strategy:
- the count of each outcome in A and in B, and the difference (B - A);
- how the outcome changed from A to B on each task: kept correct, gained (became correct), lost (was correct),
  other changes, unchanged.
Writes the figure `<B>/figures/compare_outcomes_<A name>.png`: share of each outcome, A bar above B bar, per
strategy, one panel per model. Re-run extend_results.py on both folders first after new runs."""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from compare_common import (SIDES, finish_figure, load_comparison, read_options, style_paired_axis,
                            write_side_names)
from plot_results import OUTCOMES, draw_outcome_bars, label_rows, outcome_legend

CHANGES = ["kept correct", "gained", "lost", "other change", "unchanged"]


def add_categories(runs):
    """Add `category_A` and `category_B`: the outcome, or "failed call"."""
    for side in SIDES:
        runs[f"category_{side}"] = runs[f"outcome_{side}"].mask(runs[f"failed_{side}"], "failed call")
    return runs


# --- Tables ---
def count_by_strategy(comparison, column, values):
    """Table model x strategy (in the order of the figure), with the number of tasks for each value of `column`."""
    counts = comparison.runs.groupby(["model", "strategy"])[column].value_counts().unstack(fill_value=0)
    in_order = pd.MultiIndex.from_product([comparison.models, comparison.strategies])
    return (counts.reindex(columns=values, fill_value=0)
            .reindex(in_order.intersection(counts.index, sort=False))
            .rename_axis(columns=None))


def change_of_task(run):
    """What happened to one task from A to B."""
    before, after = run.category_A, run.category_B
    if before == after:
        return "kept correct" if after == "correct" else "unchanged"
    if after == "correct":
        return "gained"
    if before == "correct":
        return "lost"
    return "other change"


def print_tables(comparison):
    names = comparison.names
    counts = {side: count_by_strategy(comparison, f"category_{side}", OUTCOMES) for side in SIDES}
    print("Outcome counts:")
    print(pd.concat({names["A"]: counts["A"], names["B"]: counts["B"],
                     f"{names['B']} - {names['A']}": counts["B"] - counts["A"]}, axis=1).to_string())

    comparison.runs["change"] = comparison.runs.apply(change_of_task, axis=1)
    print(f"\nPer task, from {names['A']} to {names['B']} (gained = became correct, lost = was correct):")
    print(count_by_strategy(comparison, "change", CHANGES).to_string(), end="\n\n")


# --- Figure ---
def plot_outcomes(comparison, name):
    """Share of each outcome, one panel per model: for each strategy, the bar of A above the bar of B."""
    runs, models, strategies = comparison.runs, comparison.models, comparison.strategies
    rows = np.arange(len(strategies))
    fig, axes = plt.subplots(1, len(models), figsize=(4.6 * len(models), 0.75 * len(strategies) + 1.8), sharey=True,
                             squeeze=False)
    axes = axes[0]

    for ax, model in zip(axes, models):
        model_runs = runs[runs.model == model]
        was_run = np.isin(strategies, model_runs.strategy)
        for side, offset in [("A", -0.2), ("B", 0.2)]:
            shares = pd.crosstab(model_runs.strategy, model_runs[f"category_{side}"], normalize="index")
            # A strategy that this model didn't run stays a row of NaN: no bar.
            shares = shares.reindex(columns=OUTCOMES, fill_value=0).reindex(index=strategies)
            draw_outcome_bars(ax, shares, OUTCOMES, fontsize=6.5, positions=rows + offset, height=0.38, gap=1.5)
            write_side_names(ax, (rows + offset)[was_run], comparison.names[side])
        style_paired_axis(ax, model, comparison.names)
    label_rows(axes[0], rows, strategies)

    found = {*runs.category_A, *runs.category_B}
    present = [outcome for outcome in OUTCOMES if outcome in found]
    title = f"Outcomes per strategy, {comparison.title_end}. Failed call = api_error or timeout"
    finish_figure(fig, comparison.figure_path(name), title, outcome_legend(present), len(present), bottom=0.06,
                  top=0.985)


def main():
    options = read_options("Compare the outcomes of 2 results folders (details: docstring).")
    comparison = load_comparison(options)
    add_categories(comparison.runs)
    comparison.print_header()

    pd.set_option("display.width", 250)
    print_tables(comparison)
    plot_outcomes(comparison, f"compare_outcomes_{options.folder_a.name}")


if __name__ == "__main__":
    main()
