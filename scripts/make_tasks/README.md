# Make task sets and few-shot examples

Run the scripts from the project root. Each one explains its rules and options at the top of its file. The main task
sets are built by the `tasks build` command; these scripts derive other ones from them.

**Airports** (in `tasks/airports/`)

| Script | What it does | Writes |
|---|---|---|
| `subset_by_difficulty.py` | Picks tasks among the paper's 108, the same number per difficulty band | `v5_ctx_resampled50` |
| `build_easy_hard_tasks.py` | Builds our own tasks, by difficulty level | `easy_medium-easy_medium-hard_hard_40`, `easy_hard_20` (`--levels easy hard`), `easy_medium_hard_30` (before `medium` was renamed `medium-hard`) |

The levels of `build_easy_hard_tasks.py` are in `levels/`, one JSON file per level (file name = level name). To add a
level, add a file there. Don't change a level that has runs. Test levels, which must not be built with the real ones,
go in another folder (`--levels-folder FOLDER --name NAME`).

**Football** (in `tasks/football/`), in the order to run them

| Script | What it does | Writes |
|---|---|---|
| `football_lift_stats.py` | Turns the season statistics into properties of the player (or team) | `snapshot_lifted` |
| `football_identifier_mix.py` | Adds the player's name and team to G at random (after `tasks build`) | `v1_ctx_idmix` |
| `football_identifier_mix_noctx.py` | Makes the same tasks without context | `v1_noctx_idmix` |
| `football_add_identifier.py` | Other version: adds the player's name to every task | `v1_ctx_id` |
| `export_football_lifted.py` | Exports the football graph for Neo4j, to share it | `exports/football_lifted/` |

**Few-shot examples** (in `data/examples/`)

| Script | What it does |
|---|---|
| `build_fewshot_examples_v2.py` | Builds the examples of the paper's 1, 3 and 5-shot prompts |
| `build_fewshot_examples.py` | First version, for the older task sets |
