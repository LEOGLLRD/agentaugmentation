# Analyze the results of the runs

These scripts read a results folder (the `output_dir` of a config) and never change the runs. Run them from the project
root, with `.venv/bin/python`. Each one explains its options at the top of its file.

```
results.csv ──> score_albert.py                     scores, printed
     │
     └──> extend_results.py ──> results_extended.csv ──> plot_results.py        figures of one folder
                                                    ├──> compare_results.py     two folders: F1 and precision
                                                    └──> compare_outcomes.py    two folders: correct / wrong / abstained
```

| Script | Use it to |
|---|---|
| `score_albert.py` | Get the F1 of each prompt and model, and the difference with the baseline prompt |
| `extend_results.py` | Make `results_extended.csv`, which the 3 scripts below need. **Run it again after each import** |
| `plot_results.py` | Draw the F1 and the outcomes of one folder (`--split 5` separates the tasks by difficulty) |
| `compare_results.py` | Compare the F1 and precision of two folders |
| `compare_outcomes.py` | Compare the outcomes of two folders, and see which tasks were gained or lost |
| `compare_common.py` | Nothing on its own: the code shared by the 2 compare scripts |

After importing new results:

```bash
.venv/bin/python scripts/analyze_results/extend_results.py --dir <results folder>
.venv/bin/python scripts/analyze_results/score_albert.py --dir <results folder> --no-ci
.venv/bin/python scripts/analyze_results/plot_results.py --dir <results folder>
```

For tasks that are not in `tasks/airports/v5_ctx`, such as the easy / hard ones, also give their folder to
`extend_results.py`: `--tasks tasks/airports/easy_hard_20`.
