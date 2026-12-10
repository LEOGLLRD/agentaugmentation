# CLAUDE.md

Work in progress: measure the impact of new prompts on Strategy A, with the rest of the pipeline kept as in the
paper (tasks, parsing, scoring). Models run on the Albert API (DINUM, OpenAI-compatible).

## Rules
- Claude has access only to the project, and the claude's temp folder. If more acces needed, ask me.
- Do not modify `src/strategy_a/runner.py`, `cli.py` or `config.py`.
- Do not edit `paper_input()` or `render_known()` in `src/strategy_a/templates.py`: they write the input of the
  paper's prompts and of the `zero` baseline. New wordings go in template files (`PAPER_INPUT` and related sections).
- Do not edit `templates/figure2/` (the paper's prompts).
- Never edit a prompt file that has runs: a finished run is keyed by (task_id, model id, variant id, run_index), not
  by the prompt text or the params. A new wording means a new file (`name.vN.txt`) and a new variant id; changed
  model settings mean a new model id.
- `.env.example` is tracked by git and stays the template (`NEO4J_PASSWORD=change-me`). Real passwords live only in
  `.env` (git-ignored, loaded by the CLIs). Never write a real password into `.env.example`.
- The Albert key is in the `ALBERT_KEY` env var. Never write it into files or outputs. A second Albert account's
  key is in `ALBERT_KEY_2`, used by gpt-oss and deepseek in the think_108 config (`api_key_env` per model;
  gemma has `ALBERT_KEY` alone, with `max_concurrency: 8`). The key is not part
  of the cache key and doesn't change answers, so the model id stays the same.
- The user runs long commands (`strategy-a run`) in their own terminal: give them the command, do not start the run.
  Short checks (`strategy-a check`, `render`, scoring) are fine to run.

## Setup

- Python environment: `.venv/` (uv). Use `.venv/bin/strategy-a`, `.venv/bin/python`;
  install with `uv pip install --python .venv/bin/python <package>`.
- Config in use: `configs/strategy_a_v5_ctx_albert_think_108.yaml`. It has the paper's 108 tasks and thinking ON at
  effort low for the 3 models:
  - `albert-gpt-oss-120b`;
  - `albert-gemma4-31b-think-low`;
  - `albert-deepseek-v4-flash-think-low`.

  The older configs `strategy_a_v5_ctx_albert.yaml` (243 tasks) and `strategy_a_v5_ctx_albert_108.yaml` have Gemma
  and deepseek with thinking off. They are no longer used.
- All Albert configs write to `results/airports/v5_ctx/strategy_a_albert/`. The paper's own results, kept for
  comparison, are in `results/airports/v5_ctx/strategy_a/`.
- Custom prompts: `templates/custom/`. Add a new one to the three Albert configs as
  `- {id: ..., file: ..., output: csv}`.
- Scoring: `.venv/bin/python scripts/score_albert.py <variant ids>`. It scores run 1 on the 108 tasks with the
  thinking models (`--all` adds gemma/deepseek without thinking), and reports a paired bootstrap of each variant
  against `zero`. `--no-ci` turns off every bootstrap: no "F1 95%" column (the slow part, ~8 s per model × prompt), and
  only the difference with `zero`, without its 95% range or `P(better)`. ~1 s instead of minutes.
- Extended results: `.venv/bin/python scripts/extend_results.py [--dir PATH]` writes `results_extended.csv` next to
  `results.csv` (one row per run: `g`, `h`, `prediction`, `outcome`, prompt text...). It's read-only on the run files,
  and it's a snapshot: re-run it after new runs. Column definitions: the script's docstring.
  It renames `variant` to `strategy`, and sets `outcome = system_stop` for `truncated` runs. Both only in the extended
  file: `results.csv` keeps `variant`, and `score_albert.py` still counts truncated runs as `abstained` (2026-12-08).
- Figures: `.venv/bin/python scripts/plot_results.py [--dir PATH] [--all] [prompts]` reads only
  `results_extended.csv` (same selection as `score_albert.py`) and writes `figures/f1.png` and `figures/outcomes.png`
  in the results folder. `f1.png` has F1 and precision, both matching `score_albert.py`; failed calls are shown
  apart in `outcomes.png`. All figure scripts also write a `.svg` next to each `.png` (for slides).
- Comparing 2 configs: `.venv/bin/python scripts/compare_results.py <folder A> <folder B> [--all] [--name-a X] [--name-b Y] [prompts]`, from both
  `results_extended.csv`, paired on the same tasks. Prints F1 A/B and diff (also on tasks where both runs are `ok`),
  precision, failed share; writes `<B>/figures/compare_<A name>.png` (F1 and precision), plus `_f1.png` and
  `_precision.png` alone. `compare_outcomes.py`, same arguments: outcome counts A/B, per-task changes (gained/lost
  correct...), `<B>/figures/compare_outcomes_<A name>.png`. The names given replace A/B everywhere (labels next to
  each bar, legend, title, table headers). The user's current choice: `--name-a old --name-b new`, thinking models,
  all prompts. Compare figures are at 600 dpi, `plot_results.py` at 400.
- Tests: `.venv/bin/python -m pytest -q tests`.
- Property definitions (`{property_notes}`, in every template, `zero` included): `data/property_notes/airports.yaml`
  has the original 6 and is used by all runs so far: don't change it. `airports.v2.yaml` (written by the user,
  2026-12-07) has a key for each of the 66 properties of the 243 tasks. It's used only by
  `configs/strategy_a_v5_ctx_albert_think_108_notes_v2.yaml`, a copy of the think_108 config that writes to
  `results/airports/v5_ctx/strategy_a_albert_notes_v2/`. `zero` must be run there too as the baseline. Score it with
  `score_albert.py --dir results/airports/v5_ctx/strategy_a_albert_notes_v2 <prompts>`. An empty value in a notes
  file stops every strategy-a command with a config error.

## Albert specifics

- The configs use `provider: openai`. Settings the OpenAI SDK doesn't know go under `params.extra.extra_body`.
  `think:` only works with the Ollama provider, and the openai provider silently ignores it.
- How thinking is switched on:

  | Model | Switch |
  |---|---|
  | gpt-oss | always thinks; `reasoning_effort: low` (in `params.extra`) |
  | Gemma 4 | `chat_template_kwargs: {enable_thinking: true}` |
  | deepseek v4 | `chat_template_kwargs: {thinking: true\|false}` |

  `reasoning_effort` has no clear effect on Gemma or deepseek: their thinking runs to ~800 tokens (median), sometimes
  more than 16k.
- Albert doesn't count thinking tokens separately: `tokens_reasoning` is empty, and thinking is included in
  `tokens_out`. The thinking text is in `runs.jsonl` at `calls[].response.raw.choices[0].message.reasoning`.
- `--retry-failed` only redoes `api_error` and `timeout`, not `truncated` or `parse_error`.
- The runner prints progress only every 100 runs. To see progress, count rows in `results.csv`.
- gpt-oss-20b is not on Albert (skipped).

## Prompts so far

All in `templates/custom/`, and all in the three Albert configs. Each variant id maps to a file: `zero_cypher_v3` is
`zero_cypher.v3.txt`.

| Variant id | Input written as | SYSTEM text |
|---|---|---|
| `zero` | the paper's input (`templates/figure2/zero.v2.txt`) | the paper's (baseline) |
| `zero_entityinfo`, `zero_lines` | the paper's format with another wording / one line per property | the paper's |
| `zero_cypher` (v1) | Cypher patterns | the paper's |
| `zero_cypher_v2` | Cypher | the paper's, adapted to Cypher |
| `zero_cypher_v3` | Cypher | simplified (no rule 3, "Cypher like structure"); written by the user |
| `zero_triples` (v1) | (subject, predicate, object) triples | the paper's |
| `zero_triples_v2` | triples | the v3 text with "Cypher" replaced by triples |
| `zero_lines_v2` | one line per property (as `zero_lines`) | the paper's without the entity class in rule 1 and without rule 3; written by the user |
| `zero_lines_v3` | one line per property | v2 with rule 1 "passed by the user in the USER part", rule 2 "Do your best to find the value", and no "related only to properties of nodes" line; written by the user |

Within each format, only the SYSTEM text differs between versions. `zero_cypher_v3` and `zero_triples_v2` differ only
in the input format. The v3 text has typos ("# Identify", "enrichs", "Out only"); they were kept on purpose. In `templates/renamed/` (the new naming, 2026-12-10, to be re-run) "# Identify" is fixed.

## New prompt naming (`templates/renamed/`, 2026-12-10, to be re-run)

`zero_vN_TYPE_vM.txt`: N = prompt version (the SYSTEM text), M = type version (the sentence introducing the data
in `# Identity`, on its own line: "These attributes will ..."; it is the only line that differs between types).
The USER part (data format) is the same as the matching `templates/custom/` file. All files say "given properties"
(not the paper's "specific"), "# Identity" and `"{properties_csv}"` (quoted). `zero_v0` is the baseline: the paper
text with "given properties" and "# Identity", but `{properties_csv}` left unquoted on purpose, as in the paper.

Full grid (21 files): prompt v0/v1/v2 × {paper format (`zero_vN`), cypher v0/v1, triples v0/v1, lines v0,
entityinfo v0}. Prompt v1 = v0 without "(property:value pairs)" and the entity class in instr. 1; v2 = v1 without
"real-world" and rule 3. The table in `definitions.md` lists them. All new, never run with these names; the closest
old runs: `zero_v0` = `zero`, `zero_v0_TYPE_v0` = `zero_TYPE`, `zero_v1_cypher_v1` = `zero_cypher_v2`,
`zero_v2_triples_v1` = `zero_triples_v2` (except the changes above).

The lines prompts `zero_lines_v2` and `zero_lines_v3` have no equivalent in the new naming (removed 2026-12-10).

Type sentences: v0 "transformed into property:value pairs in a property-graph database" (all types); v1 depends on
the type: Cypher "given to you with Cypher from property-graph database", triples "given to you as (subject,
predicate, object) triples". Type numbering is per type (2026-12-10). `templates/renamed/definitions.md` is the user's own notes on the scheme.

Config: `configs/strategy_a_v5_ctx_albert_think_50_renamed.yaml` (created 2026-12-10), the only one using
`templates/renamed/` (the other configs use `templates/custom/`, don't change that). Same models/keys/settings as
think_108, 50 tasks (`tasks/airports/v5_ctx_resampled50`, see below), definitions `airports.v2.yaml`, results in `results/airports/v5_ctx/strategy_a_albert_renamed/`. Variant
id = file name; `version:` = the prompt version N (the files have no `.vN` suffix). Score with
`score_albert.py --dir results/airports/v5_ctx/strategy_a_albert_renamed`: its baseline is fixed to `zero`
(`BASELINE`), absent there, so it gives no difference vs `zero_v0` until a baseline option is added.

## Results so far (run 1 only, 108 tasks; updated 2026-12-10)

- Full tables: `score_albert.py --no-ci <prompts>` (add `--dir .../strategy_a_albert_notes_v2` for the new definitions).
- What has run (all complete, 108 tasks × run 1):

  | Folder / definitions | Models | Prompts |
  |---|---|---|
  | `strategy_a_albert` (old, `airports.yaml`) | thinking ON (gpt-oss, gemma, deepseek) | `zero`, Cypher v1/v2/v3, lines v1/v2/v3, `zero_triples_v2` |
  | `strategy_a_albert` (old) | gemma/deepseek thinking OFF | `zero`, Cypher v1/v2/v3 (5 gemma `zero_cypher_v3` rows missing) |
  | `strategy_a_albert_notes_v2` (new, `airports.v2.yaml`) | thinking ON only | the same 8 prompts + `zero` |

  Not run yet: `zero_triples` v1; thinking-OFF models on lines/triples and with the new definitions; runs 2 and 3.
- Main findings (old definitions, F1):
  - deepseek (thinking ON): `zero` 0.213, Cypher v1 0.216, v2 0.280, v3 0.311 (paired 95% range vs zero
    [+0.006, +0.197]). Cypher v1 (paper SYSTEM text) doesn't help, and `zero_triples_v2` (v3 text) is 0.241: the gain
    needs both the Cypher format and the newer SYSTEM text. Lines v1/v2/v3: +0.04 at most.
  - gemma (thinking ON): every prompt within ±0.03 of `zero` (0.205). Thinking hurts gemma on `zero` (0.288 → 0.205)
    and helps deepseek.
  - gpt-oss: no prompt beats `zero` (0.280).
- New vs old definitions (`strategy_a_albert_notes_v2/comparison_with_old_definitions.md`, 24 pairs):
  - gemma better on 7 of 8 prompts (+0.016 to +0.072, higher precision each time; `zero_cypher` −0.003);
  - deepseek about the same, except `zero_cypher` +0.048 and `zero_cypher_v3` 0.311 → 0.240;
  - gpt-oss worse on 6 of 8 (−0.02 to −0.07), better on `zero_lines_v3` and `zero_triples_v2`.
  - With the new definitions, every deepseek prompt beats `zero` (+0.02 to +0.06), gemma stays within ±0.03, and
    nothing beats `zero` for gpt-oss.
  - 1 run each: differences of ±0.05 are within noise.
- Runs with no answer, counted as abstained: deepseek-think-low truncated, 7 with the old definitions (cypher_v3 2,
  lines 1, lines_v2 2, lines_v3 2), 3 with the new (zero, cypher_v3, lines). No `api_error`/`timeout` left.
- 91 old runs on `zero` from a first thinking test sit in the results under the `-think` ids (no `-low`). They are
  not used in any table.
- Next steps the user may ask for:
  - 3 runs, as in the paper;
  - then voted scoring: `evaluation.taskset.score_voted` exists, and `score_albert.py` would need to drop its
    `run_index == 1` filter and call it.
- Runs happen on a server: the user imports `results.csv`, `runs.jsonl`, `run_manifest.json` into the results
  folder. A copy taken mid-run is partial: check row counts and duplicates on (task_id, model, variant, run_index).
  After an import: `extend_results.py` (+ `--dir` for notes_v2), then the figure scripts.

## Scoring details (to explain results correctly)

- `scripts/score_albert.py` scores each run on its own, not the paper's vote over 3 runs. The F1 is 2c / (2c + 2w + a),
  as in `evaluation.taskset.metrics`.
  Precision = c / (c + w), recall = c / (c + w + a). Truncated runs and failed calls have no answer, so they count
  as abstained (a) everywhere, figure scripts included. The formulas are also explained in `leo's readme.md`.
- "F1 95%" comes from the repo's own `taskset.bootstrap`: tasks are drawn again with repeats, 1000 times.
- The comparison with `zero` (the difference, its 95% range and `P(better)`) was added in `score_albert.py`. It's a
  paired bootstrap over the same tasks, and is not in the paper.
- The 108 tasks are ids from `data/new-diff-airports_ressampled.csv` (with `newDiffMeasure` and `isUnique`),
  picked by the paper's authors out of the 243 of `tasks/airports/v5_ctx`. Those 243 form a balanced grid: node
  centrality × H stratum × G stratum × |G| in {1, 3, 5}, 3 tasks per cell. The code that picked the 108 is not in the
  repo.

## Parallelizing (discussed, not done)

- The 50 tasks (`tasks/airports/v5_ctx_resampled50`, 2026-12-10) are a subset of the 108 made by
  `scripts/subset_by_difficulty.py` (seed 0): 10 per band of `newDiffMeasure` ([0,3], (3,6], (6,9], (9,12], (12,15]),
  isUnique share kept per band, |G| spread. The 108 are not balanced on the 243's strata; all 31 isUnique tasks score > 9.
- The runner already calls the models in parallel, with `max_concurrency` workers per model (2 now). Raising it is
  the easy speed-up, and it doesn't change answers, so no new model id is needed. Watch for more `api_error`.
- Several keys for the same model: one process per key, each on its own task subset, with its own `output_dir` and
  `cache_dir`, then merge the `results.csv` and `runs.jsonl` files. Never let two processes write to the same
  results folder.
- Don't mix providers (Albert/Ollama) for the same model: it's not the same model build, and the thinking switch
  differs.

## Context builder (`context builder/`)

- `build_context_by_ids.py` exports context(n) from Neo4j to `context builder/data/*_context[_long]_selected_nodes.csv`.
  These files are git-ignored.
- Usage: run from `context builder/`, with Neo4j stopped first (the script starts and stops the DBMS itself):

  ```bash
  ../.venv/bin/python build_context_by_ids.py configs/airports.json --node-ids configs/airportsnodes_ids.txt --max-hops 3
  ```

  It covers 52,944 nodes and takes ~1.5 min.
- The root column is `node_id` (renamed from `rootId` on 2026-12-01; the data was checked identical).
  `data/Airport_context_selected_nodes.zip` still has the old `rootId` header.
- `context builder/configs/airports.json` and `soccer.json` contain the Neo4j password, and were pushed to `origin`
  (commit 2db5895). The user accepts this (2026-12-02): it's a local test DB. Nothing to fix.

## Notes

- `leo's readme.md` is the user's own notes. Update it when the setup changes, but these rules don't depend on it.
- Committed files (`CLAUDE.md`, the readme, scripts...) must not mention anything git-ignored (see `.gitignore`),
  such as the user's meeting notes folder.
- The user wants short, direct answers. When they say "just answer" or "don't modify anything", only answer.
- The user often asks in English, sometimes in French: answer in the language of the question.
- In the shell, `rm` is aliased to `rm -i`.
