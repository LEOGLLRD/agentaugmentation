# Run the paper's experiments

Each script launches a whole series of runs, one model at a time, and retries the failed ones. They call the models
(long and not free). They use the `venv/` environment, and the keys in `.env` for the 3 `zsh` ones.

| Script | What it runs |
|---|---|
| `run_v5.sh` | Airports: Strategy A with and without context, then Strategy B |
| `run_v5_memory.sh` | Airports: Strategy B search + memory, from the searches of `run_v5.sh` |
| `run_football_b.sh` | Football: Strategy B, then search + memory |
| `run_dolap2026_lineup.sh` | The 36 DOLAP 2026 tasks: Strategy A with the published prompts, then the new ones |

Launch them with `zsh scripts/run_experiments/<script>`, except the last one, which works with `sh`. Their options are
at the top of each file. To run a single config, use `strategy-a run` or `strategy-b run` instead.
