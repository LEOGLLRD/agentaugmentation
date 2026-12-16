# Analyze the paper's runs

These scripts prepare the CSV files used by the notebooks and the paper. Run them from the project root. For the
prompt tests (our own runs), see `scripts/analyze_results/` instead.

| Script | What it does |
|---|---|
| `football_idmix_scored.py` | Scores the runs of a task set: `scored/scored_runs.csv` and `scored_voted.csv` |
| `a_vs_b_per_task.py` | Compares Strategy A and Strategy B, task by task |
| `b_search_detail.py` | Lists what the Strategy B agent searched for and found |
| `energy_effort_extract.py` | Extracts the energy, the tokens and the accuracy of the runs |
| `measure_search_energy.py` | Measures the energy of one web search (Mac with Apple Silicon only) |
| `property_popularity.py` | Lists how common each property is, and how often it is hidden |
| `football_idmix_centrality.py` | Lists the centrality of the football players |
| `runs_jsonl_to_csv.py` | Turns a `runs.jsonl` into a CSV, one row per run |

`b_search_detail.py` and `energy_effort_extract.py` need the raw `runs.jsonl` files, which are too large for the
repository.
