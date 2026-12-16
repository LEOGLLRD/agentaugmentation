"""Score the Strategy A runs of a results folder (run 1), with the paper's scoring, on any task set.

    .venv/bin/python scripts/analyze_results/score_albert.py zero_cypher_v3 zero_triples_v2  # only these prompts (+ the baseline)
    .venv/bin/python scripts/analyze_results/score_albert.py --no-ci  # every prompt, no bootstrap (fast)
    .venv/bin/python scripts/analyze_results/score_albert.py --dir results/airports/v5_ctx/strategy_a_albert_renamed --no-ci
    .venv/bin/python scripts/analyze_results/score_albert.py --tasks tasks/airports/v5_ctx_resampled50 --no-ci  # only these tasks
    .venv/bin/python scripts/analyze_results/score_albert.py --all zero_cypher_v3  # + models without thinking

Tasks: by default, the ones the folder was run on (written in its run_manifest.json). --tasks FOLDER scores on another
task set, e.g. the results of the 108 tasks on the 50 only. FOLDER contains tasks.csv and ground_truth.csv.

Prints 2 parts:
- the scores of each model x prompt. `n` = number of scored properties: smaller than expected if runs are missing;
- the difference of F1 between each prompt and the baseline (`zero`, or `zero_v0` in the folders without `zero`), on the
  tasks that both have, with a paired bootstrap over the tasks.

--no-ci skips the bootstraps: no 95% ranges and no P(better), but ~1 s instead of ~8 s per model x prompt."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, "src")
from evaluation import taskset  # noqa: E402

DEFAULT_FOLDER = Path("results/airports/v5_ctx/strategy_a_albert")
NO_THINKING_MODELS = ["albert-gemma4-31b", "albert-deepseek-v4-flash"]   # only with --all
FIRST_TEST_MODELS = ["albert-gemma4-31b-think", "albert-deepseek-v4-flash-think"]   # never scored


# --- Options and data ---
def read_options():
    parser = argparse.ArgumentParser(description="Score the runs of a results folder (details: docstring).")
    parser.add_argument("prompts", nargs="*", help="prompts to score (default: all)")
    parser.add_argument("--dir", type=Path, default=DEFAULT_FOLDER, help="results folder")
    parser.add_argument("--tasks", type=Path, help="task set folder (default: the one the results were run on)")
    parser.add_argument("--all", action="store_true", help="add gemma and deepseek without thinking")
    parser.add_argument("--no-ci", action="store_true", help="no bootstrap: no 95%% ranges, no P(better)")
    return parser.parse_intermixed_args()   # prompts can be before and after the options


def find_task_folder(results_folder):
    """The task set the results were run on, from the manifest written by `strategy-a run`."""
    manifest = results_folder / "run_manifest.json"
    if not manifest.exists():
        sys.exit(f"No {manifest}: give the task set with --tasks FOLDER.")
    return Path(json.loads(manifest.read_text())["tasks_file"]["path"]).parent


def select_runs(results, tasks, with_no_thinking):
    """Run 1 of the models to score, on the chosen tasks."""
    excluded_models = FIRST_TEST_MODELS + ([] if with_no_thinking else NO_THINKING_MODELS)
    return results[results.task_id.isin(set(tasks.task_id))
                   & (results.run_index == 1)
                   & ~results.model.isin(excluded_models)]


def choose_prompts(asked, found, baseline):
    """The prompts to compare with the baseline: the ones asked, or all the ones found."""
    unknown = [prompt for prompt in asked if prompt not in found]
    if unknown:
        sys.exit(f"No runs for: {', '.join(unknown)}.\nPrompts with runs: {', '.join(sorted(found))}")
    return [prompt for prompt in (asked or sorted(found)) if prompt != baseline]


# --- Scores ---
def score_table(scored, with_ci):
    """One row per model x prompt."""
    rows = []
    for (model, prompt), group in scored.groupby(["model", "variant"]):
        metrics = taskset.metrics(group)
        row = {"model": short_name(model), "prompt": prompt, "n": metrics["properties"],
               "correct": metrics["correct"], "wrong": metrics["wrong"], "abst": metrics["abstained"],
               "F1": metrics["f1"]}
        if with_ci:
            low, high = taskset.bootstrap(group, "f1", n=1000)
            row["F1 95%"] = f"[{low:.2f}, {high:.2f}]"
        row |= {"precision": metrics["precision"], "abst_rate": metrics["abstention_rate"]}
        rows.append(row)
    return pd.DataFrame(rows)


def counts_per_task(scored):
    """Number of correct, wrong and scored properties of each task (some task sets hide several properties)."""
    return pd.DataFrame({"correct": scored.outcome == "correct", "wrong": scored.outcome == "wrong", "total": True}
                        ).groupby(scored.task_id).sum()


def f1(counts, drawn=None):
    """F1 = 2c / (2c + 2w + a) over the tasks. With `drawn` (one line of task positions per bootstrap sample): one F1
    per line."""
    if drawn is None:
        drawn = np.arange(len(counts))
    correct, wrong, total = (counts[column].to_numpy()[drawn].sum(-1) for column in ("correct", "wrong", "total"))
    abstained = total - correct - wrong
    return 2 * correct / (2 * correct + 2 * wrong + abstained)


def print_comparison(scored, prompt, baseline, with_ci, rng):
    """Difference of F1 between a prompt and the baseline, for each model that ran both."""
    print(f"\nF1({prompt}) - F1({baseline})" + (", paired bootstrap over the tasks:" if with_ci else ":"))
    for model, group in scored.groupby("model"):
        prompt_counts = counts_per_task(group[group.variant == prompt])
        baseline_counts = counts_per_task(group[group.variant == baseline])
        shared_tasks = prompt_counts.index.intersection(baseline_counts.index)
        if shared_tasks.empty:
            continue
        prompt_counts, baseline_counts = prompt_counts.loc[shared_tasks], baseline_counts.loc[shared_tasks]

        line = f"  {short_name(model):33} {f1(prompt_counts) - f1(baseline_counts):+.3f}"
        if with_ci:
            # Paired: each bootstrap sample draws the same tasks for the prompt and for the baseline.
            drawn = rng.integers(0, len(shared_tasks), (2000, len(shared_tasks)))
            differences = f1(prompt_counts, drawn) - f1(baseline_counts, drawn)
            low, high = np.percentile(differences, [2.5, 97.5])
            line += f"  95% [{low:+.3f}, {high:+.3f}]  P(better)={np.mean(differences > 0):.2f}"
        print(line)


def short_name(model):
    return model.replace("albert-", "")


def main():
    options = read_options()
    with_ci = not options.no_ci

    task_folder = options.tasks or find_task_folder(options.dir)
    tasks = taskset.load_tasks(task_folder / "tasks.csv")
    truth = taskset.load_ground_truth(task_folder / "ground_truth.csv")
    runs = select_runs(taskset.load_results(options.dir), tasks, options.all)
    if runs.empty:
        sys.exit(f"No runs in {options.dir} for the tasks of {task_folder}.")
    print(f"Tasks: {task_folder} ({runs.task_id.nunique()} of its {len(tasks)} tasks have runs)\n")

    found = set(runs.variant)
    baseline = "zero" if "zero" in found else "zero_v0"
    prompts = choose_prompts(options.prompts, found, baseline)
    scored = taskset.score_runs(runs[runs.variant.isin([baseline, *prompts])], tasks, truth)

    pd.set_option("display.width", 200)
    pd.set_option("display.float_format", "{:.3f}".format)
    print(score_table(scored, with_ci).to_string(index=False))

    if baseline not in found:
        print(f"\nNo run of {baseline} here: no comparison.")
        return
    rng = np.random.default_rng(0)   # fixed seed: same ranges at each call
    for prompt in prompts:
        print_comparison(scored, prompt, baseline, with_ci, rng)


if __name__ == "__main__":
    main()
