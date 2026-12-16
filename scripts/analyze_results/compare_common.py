"""What compare_results.py and compare_outcomes.py share: the options, the pairing of the 2 folders, and the drawing of
paired bars (A above B). Not a script to run."""
import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.transforms import blended_transform_factory

from plot_results import LIGHT_TEXT, TEXT, baseline_first, models_to_draw, short_name, style_axis

KEY = ["task_id", "model", "strategy"]   # one run in each folder
SIDES = ["A", "B"]


@dataclass
class Comparison:
    """The runs of the 2 folders side by side, and how to show them."""
    runs: pd.DataFrame   # one row per (task, model, strategy) present in both folders; columns ending in _A and _B
    folders: dict        # {"A": folder, "B": folder}
    names: dict          # {"A": name shown, "B": name shown}
    models: list         # short names, in panel order
    strategies: list     # in row order, the baseline first

    @property
    def title_end(self):
        return f"{self.names['A']} vs {self.names['B']} ({self.runs.task_id.nunique()} tasks, run 1)"

    def print_header(self):
        for side in SIDES:
            print(f"{side} = {self.names[side]} ({self.folders[side]})")
        print(f"{self.runs.task_id.nunique()} tasks in common\n")

    def figure_path(self, name):
        """Path of a figure in B's figures/ folder, without the extension."""
        folder = self.folders["B"] / "figures"
        folder.mkdir(exist_ok=True)
        return folder / name


# --- Options and data ---
def read_options(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("folder_a", type=Path, help="first results folder (A)")
    parser.add_argument("folder_b", type=Path, help="second results folder (B), where the figures are written")
    parser.add_argument("strategies", nargs="*", help="strategies to compare (default: all)")
    parser.add_argument("--tasks", type=Path, help="task set folder: compare only on its tasks")
    parser.add_argument("--all", action="store_true", help="add gemma and deepseek without thinking")
    parser.add_argument("--name-a", help="name shown for A (default: its folder name)")
    parser.add_argument("--name-b", help="name shown for B (default: its folder name)")
    return parser.parse_intermixed_args()   # strategies can be before and after the options


def load_run_1(folder):
    """The run 1 of each (task, model, strategy) of a folder, with `failed` = the call itself failed."""
    path = folder / "results_extended.csv"
    if not path.exists():
        sys.exit(f"No {path}: run extend_results.py on this folder first.")
    runs = pd.read_csv(path, usecols=[*KEY, "run_index", "outcome", "status"])
    runs = runs[runs.run_index == 1].drop(columns="run_index").drop_duplicates(KEY, keep="last")
    return runs.assign(failed=runs.status.isin(["api_error", "timeout"]))


def load_comparison(options):
    """Pair the runs of the 2 folders: only the (task, model, strategy) that both have are kept."""
    runs = load_run_1(options.folder_a).merge(load_run_1(options.folder_b), on=KEY, suffixes=("_A", "_B"))

    models = models_to_draw(runs.model, options.all)
    runs = runs[runs.model.isin(models)]
    if options.strategies:
        runs = runs[runs.strategy.isin(options.strategies)]
    if options.tasks:
        runs = runs[runs.task_id.isin(pd.read_csv(options.tasks / "tasks.csv", usecols=["task_id"]).task_id)]
    if runs.empty:
        sys.exit("Nothing in common between the 2 folders for these tasks / models / strategies.\n"
                 "The ids must be the same in both: for example, `zero` and `zero_v0` are not paired.")

    models = [short_name(model) for model in models if model in set(runs.model)]
    runs = runs.assign(model=runs.model.map(short_name))
    _, strategies = baseline_first(runs.strategy)
    return Comparison(runs, folders={"A": options.folder_a, "B": options.folder_b},
                      names={"A": options.name_a or options.folder_a.name,
                             "B": options.name_b or options.folder_b.name},
                      models=models, strategies=strategies)


# --- Drawing ---
def style_paired_axis(ax, title, names):
    style_axis(ax, title)
    longest_name = max(len(name) for name in names.values())
    ax.tick_params(axis="y", pad=6 + 4.2 * longest_name)   # room between the strategy and the bar for the A / B names


def write_side_names(ax, positions, name):
    """Write the name of A or B just left of its bars (x = fraction of the panel, y = position of the row)."""
    transform = blended_transform_factory(ax.transAxes, ax.transData)
    for position in positions:
        ax.text(-0.01, position, name, transform=transform, ha="right", va="center", fontsize=7, color=LIGHT_TEXT)


def finish_figure(fig, path, title, legend, legend_columns, bottom, top):
    """Add the title and the legend, then write the .png and the .svg. bottom, top = limits of the panels, as shares of
    the figure height."""
    fig.legend(handles=legend, loc="lower center", ncol=legend_columns, frameon=False, fontsize=9)
    fig.suptitle(title, fontsize=10, color=TEXT, x=0.01, ha="left")
    fig.tight_layout(rect=(0, bottom, 1, top))
    fig.savefig(f"{path}.png", dpi=600)
    fig.savefig(f"{path}.svg")   # vector: sharp in slides
    plt.close(fig)
    print(f"Wrote {path}.png (+ .svg)")
