# CLAUDE.md

Work in progress: measure the impact of new prompts on Strategy A, with the rest of the pipeline kept as in the
paper (tasks, parsing, scoring). Models run on the Albert API (DINUM, OpenAI-compatible).

## Rules
- Claude has access only to the project, and the claude's temp folder. If more access is needed, ask the user.
- Do not modify `src/strategy_a/runner.py`, `cli.py` or `config.py`.
- Do not edit `paper_input()` or `render_known()` in `src/strategy_a/templates.py` (the paper's input and the `zero`
  baseline), nor `templates/figure2/` (the paper's prompts). New wordings go in template files.
- Never edit a prompt file that has runs (all of `templates/custom/` and `templates/renamed/`, except
  `zero_entityinfo.v1.txt`): finished runs are keyed by (task_id, model id, variant id, run_index), not by the prompt
  text or the params. New wording = new file + new variant id; changed model settings = new model id.
- Don't change the existing configs on `templates/custom/` to add renamed prompts. Don't change
  `data/property_notes/airports.yaml`.
- Never write an Albert key or a real password into files or outputs, `.env.example` included (it's a tracked template).
- The user runs long commands (`strategy-a run`) in their own terminal, on a server: give them the command, do not
  start the run. Short checks (`strategy-a check`, `render`, scoring) are fine.
- Committed files must not mention anything git-ignored (notes, local folders...).
- Short, direct answers, in the language of the question (English or French). "Just answer" = change nothing.
- `rm` is aliased to `rm -i`. `leo's readme.md` is the user's own notes: update it when the setup changes.
- When writing, modifying code, make it readable and maintainable by a human. Add comments to explain.

## Current state (2026-12-17)

Four sets of results with the **renamed prompts** (21 prompts, definitions `airports.v2.yaml`, baseline `zero_v0`),
run 1 only. All are imported and complete, with extended results and figures.

**50 paper tasks × 3 models** (`think_50_renamed`): 3150 rows, all `ok` except 2 deepseek `truncated`.
- No prompt clearly beats `zero_v0`: over the 3 models together, every 95% interval of the difference includes 0 (best:
  `zero_v0_cypher_v1`, +0.056 [-0.029, +0.139]).
- `diff` (see Scoring) is known for 45 of the 50 tasks, and is exactly 0 for 29 of them.

**Our own 10 easy + 10 hard tasks × 4 models** (`easy_hard_20`, the 3 Albert models + Qwen): 1680 rows, all `ok`.
H = the airport's name. Easy (`diff` 0): G = IATA code. Hard (`diff` 10): G = region of the country; there the user
wants the model to abstain, so F1 = 0 means nothing on these tasks.
- Hard: deepseek, gemma and gpt-oss always abstain; Qwen 198 times out of 210 (its 12 errors copy the input).
- Easy, correct out of 210: deepseek 157, gpt-oss 123, Qwen 74, gemma 21.
- gemma has exactly 1 correct out of 10 with every prompt. Not a bug: it knows only Christchurch (CHC), and mostly
  guesses the other codes instead of abstaining. This set can't compare prompts on F1 for gemma.
- The scoring is strict on names ("Dushanbe International Airport" is wrong for "Dushanbe Airport"), which costs
  deepseek the most.

**Same set + 10 medium tasks** (`easy_medium_hard_30`, imported 2026-12-16): 2520 rows, complete, all `ok` except 1
deepseek `truncated`. The 1680 easy/hard rows are a copy of the ones above (only `task_set_version` changed). Medium
(`diff` 5): G = `commercial_flights` + the country's `armed_forces`, on 10 European airports (2 are also in easy/hard).
- Medium is nearly impossible: 2 correct out of 840 (both Münster Osnabrück), so F1 can't compare prompts there.
- Medium, wrong out of 210 (the rest abstained): gemma 103, deepseek 40, gpt-oss 27, Qwen 0. On hard, gemma, deepseek
  and gpt-oss always abstained: more given properties made them guess more, not better.

**4 levels, 40 tasks** (`easy_medium-easy_medium-hard_hard_40`, imported 2026-12-17, all with `airports.v2.yaml`): 3360 rows,
complete, all `ok` except the same deepseek `truncated`. The same 30 tasks (same ids, rows copied; `medium` is now
`medium-hard`, `diff` 7) + 10 `medium-easy` (`diff` 3): G = the airport's name, H = its country's `armed_forces`, on the easy airports.
- Medium-easy is unusable: 836 of 840 abstained (the 4 answers are deepseek: 1 correct, 3 wrong). Mostly the models say that
  an airport has no armed forces: the prompt asks for "properties of this entity". They don't look for the country.
- A first medium-easy run with `airports.v3.yaml` (v2 + "[property of the country]"), deleted because it mixed two
  definitions in one set, had fewer abstentions: 721 of 840 (32 correct, 87 wrong). No config uses v3 now.
- The scoring reads "1,400,000" as 1, so it is counted wrong: check the answers with thousands separators.

**Test: properties of the airport's country** (2026-12-18, local, tasks and results not kept): G = the airport's name,
H = one property of its country, definitions `airports.v4.yaml`, 3 airports (LFLU, NZCH, KBNG), 3 Albert models,
`zero_v0` and `zero_v2_cypher_v1`, 90 runs. Out of 18:
`armed_forces` and `life_expectancy` 18 abstained, `unemployment` 14 abstained / 4 correct, `gasoline_price` 8 / 6 correct / 4 wrong,
`currency_code` 16 correct. Reasonings: "not applicable to an airport", the prompt asks for the entity's own properties.

Open points:
- Runs 2 and 3 are not done. Voted scoring over 3 runs as in the paper: `evaluation.taskset.score_voted` exists, but
  `score_albert.py` keeps only `run_index == 1`.

## Renamed prompts (`templates/renamed/`)

`zero_vN[_TYPE_vM].txt`, variant id = file name. Full description: `templates/renamed/definitions.md`.
- N = prompt version (SYSTEM text). v0 = paper text; v1 = v0 without "(property:value pairs)" and the entity class in
  rule 1; v2 = v1 without "real-world" in rule 1 and without rule 3; v3 = v2 without "of this entity" in rule 2, with a
  new rule 3: the given properties can come from another node, and the node and path of each H property
  (`{target_provenance}`). All 7 v3 files exist (`zero_v3`, `zero_v3_TYPE_vM`), no runs yet.
- TYPE = data format: none (paper format), cypher, triples, lines, entityinfo. M = the sentence introducing the data in
  `# Identity`: v0 "transformed into property:value pairs..." (all types), v1 "given to you with Cypher..." / "given
  to you as (subject, predicate, object) triples" (cypher and triples only).
- All combinations exist. Compare the same type and M for the prompt effect, the same N for the type sentence effect.
- All have `"{properties_csv}"` in quotes except `zero_v0`, unquoted on purpose (baseline, as in the paper). So
  `zero_v0` vs `zero_v0_TYPE_v0` also differs by the quotes.
- `version:` in the config = N (required, as the file names have no `.vN`).
- Closest old ids: `zero_v0` = `zero`, `zero_v0_TYPE_v0` = `zero_TYPE`, `zero_v1_cypher_v1` = `zero_cypher_v2`,
  `zero_v2_triples_v1` = `zero_triples_v2` (small wording differences). Nothing for `zero_lines_v2/v3`.

## Old prompts (`templates/custom/`, id `zero_cypher_v3` = `zero_cypher.v3.txt`)

`zero` is `templates/figure2/zero.v2.txt`. Every v1 has the paper's SYSTEM text; later versions change only the SYSTEM text:
- `zero_cypher_v2`: SYSTEM adapted to Cypher. `zero_cypher_v3`: simplified, "Cypher like structure", no rule 3.
- `zero_triples_v2`: the cypher_v3 text adapted to triples.
- `zero_lines_v2`: no entity class, no rule 3. `zero_lines_v3`: v2 + "Do your best to find the value", no "related only
  to properties of nodes" line.
- `zero_entityinfo`: `zero` with "Information coming from the entity itself:" instead of "input:".
- The typos in the v3 text ("# Identify"...) were kept on purpose.

How templates work (sections `### PAPER_INPUT`, `OWN_PROPERTY`, `NO_CONTEXT`..., placeholders): docstring of
`src/strategy_a/templates.py`. G = known properties (own + context), H = properties to find (always 1 in v5_ctx).

## Configs, tasks, definitions

| Config (`configs/strategy_a_v5_ctx_albert_...`) | Tasks | Definitions | Results (`results/airports/v5_ctx/...`) |
|---|---|---|---|
| `think_50_renamed` | 50 | `airports.v2.yaml` | `strategy_a_albert_renamed` |
| `think_108_notes_v2` | 108 | `airports.v2.yaml` ("new") | `strategy_a_albert_notes_v2` |
| `think_108` | 108 | `airports.yaml` ("old") | `strategy_a_albert` |
| (no suffix), `108`: thinking off, no longer used | 243, 108 | `airports.yaml` | `strategy_a_albert` |

- Easy / hard: `configs/strategy_a_easy_hard_20_albert_think_renamed.yaml`, tasks `tasks/airports/easy_hard_20`,
  definitions `airports.v2.yaml`, results `results/airports/easy_hard_20/strategy_a_albert_renamed_20_easy_hard`.
- Easy / medium / hard: `configs/strategy_a_easy_medium_hard_30_albert_think_renamed.yaml`, tasks
  `tasks/airports/easy_medium_hard_30`, same definitions, results `results/airports/easy_medium_hard_30/strategy_a_albert_renamed_30_easy_medium_hard`.
- 4 levels: `configs/strategy_a_4_levels_40_albert_think_renamed_notes_v2.yaml`, tasks `tasks/airports/easy_medium-easy_medium-hard_hard_40`,
  definitions `airports.v2.yaml`, results `results/airports/easy_medium-easy_medium-hard_hard_40/strategy_a_albert_renamed_notes_v2`.
- 4 levels, prompt v3: `configs/strategy_a_4_levels_40_albert_think_renamed_notes_v4.yaml`, same tasks, definitions
  `airports.v4.yaml`, all 28 prompts (the 21 + the 7 v3; 4480 runs with `--runs 1`), results
  `.../easy_medium-easy_medium-hard_hard_40/strategy_a_albert_renamed_notes_v4` (not run yet).
- Paper's own results: `results/airports/v5_ctx/strategy_a/`.
- Definitions (`{property_notes}`, in every prompt): `airports.yaml` has 6, `airports.v2.yaml` (by the user) all 66.
  An empty value in a notes file stops every strategy-a command.
- `airports.v4.yaml` (config of the prompt v3 only, not run yet): the definitions the user recovered from the dataset's sources
  (`final_dictionary.csv`), only Confirmed or Reliable, with their unit, without the details on how the graph was
  built (joins, keys, files). Keyed by node (`Airport.name`, `City.name`):
  the prompt takes the key of the property's own node, else its bare name (`note_key()` in `templates.py`; v2 prompts
  unchanged). No definition for runways, runwaysLength, runwaysWidth, distCity, Country latitude/longitude, and the
  ROUTE_TO distance, duration, price.
- 243 tasks (`tasks/airports/v5_ctx`): balanced grid, centrality × H stratum × G stratum × |G| in {1, 3, 5}, 3 per cell.
- 108 (`v5_ctx_resampled108`): picked by the paper's authors, ids in `data/new-diff-airports_ressampled.csv`
  (`newDiffMeasure`, `isUnique`). Not balanced on those strata; selection code not in the repo.
- 50 (`v5_ctx_resampled50`): 10 of the 108 per `newDiffMeasure` band of width 3, isUnique share kept, |G| spread
  (`scripts/make_tasks/subset_by_difficulty.py`, seed 0).
- `easy_hard_20`: same 10 random airports for both levels, one per country (`scripts/make_tasks/build_easy_hard_tasks.py
  --levels easy hard`). Extra columns `level` and `diff`, set by hand.
- `easy_medium_hard_30`: the same 20 tasks (same ids) + 10 medium (same script, before `medium` was renamed
  `medium-hard`: kept as it is, with `diff` 5).
- `easy_medium-easy_medium-hard_hard_40`: the same 30 tasks + 10 medium-easy (same script, all the levels). To add a level, add a JSON file in `scripts/make_tasks/levels/` (file name = level
  name; diff, hidden and given properties, text). Don't change a level that has runs.

## Commands

Environment: `.venv/` (`uv pip install --python .venv/bin/python -e ".[dev,local,api,reports]"`). Run from the project root.
Our scripts are in `scripts/analyze_results/` (scores, extended results, figures, comparisons) and `scripts/make_tasks/`
(task sets). The paper authors' scripts are in `make_tasks/`, `paper_analysis/` and `run_experiments/`. Each folder has a
README to keep up to date. Every script below takes prompt ids as arguments and `--all` adds the models without thinking, except `extend_results.py`.

- `strategy-a check --config C [--ping]`; `strategy-a render --config C --models M --templates V --task ID`.
- `strategy-a run --config C --runs 1 [--models M] [--templates V] [--retry-failed]`: skips finished runs, Ctrl-C is
  safe. `--retry-failed` redoes only `api_error` and `timeout`, not `truncated` or `parse_error`.
- `scripts/analyze_results/score_albert.py [--dir FOLDER] [--tasks TASK_FOLDER] [--no-ci] <prompts>`: run 1, thinking models, every
  prompt if none is given. Tasks: by default the ones of the folder's `run_manifest.json`; `--tasks` scores on another
  set (e.g. the 108 results on the 50 tasks). Baseline: `zero`, or `zero_v0` if there is no `zero`.
  `--no-ci` skips the bootstraps (~1 s instead of minutes).
- `scripts/analyze_results/extend_results.py [--dir FOLDER] [--tasks TASK_FOLDER]`: writes `results_extended.csv` (a snapshot: redo
  after each import). There, `variant` is named `strategy` and truncated runs have `outcome = system_stop`. `--tasks`
  is needed for tasks that are not in `v5_ctx` (`--tasks tasks/airports/easy_hard_20`).
- `scripts/analyze_results/plot_results.py [--dir FOLDER] [--split 5]`: `figures/f1` and `outcomes`, from `results_extended.csv`.
  `--split` takes one or several values of `diff` (`--split 0,3,6`) and makes separate figures per group (`--split each`: one
  group per exact value, for easy / medium / hard), plus
  `overview_diff`. Outcome colors (the user's choice, also in `compare_outcomes.py`): green = correct, red = wrong,
  blue = abstained.
- `scripts/analyze_results/compare_results.py` (F1, precision) and `compare_outcomes.py`: `<folder A> <folder B> --name-a old
  --name-b new` (the user's names), figures in B's `figures/`. Any task set: they pair the runs with the same task, model and
  prompt id in both folders (`zero` and `zero_v0` are not paired); `--tasks TASK_FOLDER` keeps only its tasks. Shared
  code in `scripts/analyze_results/compare_common.py`, which reuses the style of `plot_results.py`.
- All figures are `.png` + `.svg` (for slides).
- Tests: `.venv/bin/python -m pytest -q tests`.

After importing server results (`results.csv`, `runs.jsonl`, `run_manifest.json`): check row counts, statuses and
duplicates on (task_id, model, variant, run_index), then `extend_results.py`, then the figures.

## Albert and Unsloth

- Model ids: `albert-gpt-oss-120b`, `albert-gemma4-31b-think-low`, `albert-deepseek-v4-flash-think-low`.
- Keys in env vars or `.env` (a value already set in the shell wins): gemma `ALBERT_KEY`, gpt-oss `ALBERT_KEY_2`,
  deepseek `ALBERT_KEY_3` (`ALBERT_KEY_2` in notes_v2). Changing key doesn't change the model id.
- 401 = key missing or wrong; 429 = quota. The error text is in `runs.jsonl`, `parse_events`.
- gemma on `ALBERT_KEY` seems limited to ~500 requests per day (deduced from the 429, not confirmed): retrying the same
  day doesn't help, and one run of the 50 tasks × 21 prompts needs 1050. gpt-oss (`ALBERT_KEY_2`): 1000 per day (from
  the user). One run of the 40 tasks × 28 prompts needs 1120 per model.
- `provider: openai`; extra settings go under `params.extra.extra_body` (`think:` is silently ignored). Thinking: gpt-oss
  always (`reasoning_effort: low`), gemma `chat_template_kwargs: {enable_thinking: true}`, deepseek
  `chat_template_kwargs: {thinking: true}`. `reasoning_effort` has no clear effect on gemma and deepseek.
- Thinking tokens are included in `tokens_out`; the text is in `runs.jsonl` at
  `calls[].response.raw.choices[0].message.reasoning`.
- Faster: raise `max_concurrency` (no new id needed), within the quota. Never let 2 processes write to the same results
  folder: with several keys for one model, split the tasks with separate `output_dir`/`cache_dir`, then merge. Don't
  mix providers for one model.

- Qwen (`Qwen4-35B-A3B-MLX-4bit-think-low`) runs on the user's Unsloth server, not on Albert: key `UNSLOTH_KEY`, address
  in the config (it changes when the tunnel restarts). The `model` must be the full `unsloth/Qwen4-35B-A3B-MLX-4bit`,
  the short name gives a 404. `reasoning_effort` and `enable_thinking` both have an effect on it.
- Run all the models with one `strategy-a run` command: they run in parallel, each with its own `max_concurrency`.

## Scoring

- Each run is scored on its own (not the paper's vote over 3 runs). F1 = 2c / (2c + 2w + a), precision = c / (c + w),
  recall = c / (c + w + a). Truncated and failed runs count as abstained (a).
- `diff` (column of `results_extended.csv`) = the new difficulty, `condDiffMeasure` in `data/airport new diff.csv`, or
  the task set's own `diff` column if it has one. Empty when unknown.
- "F1 95%" is the repo's `taskset.bootstrap`. The paired bootstrap against `zero` was added here, it's not in the paper.

## Results with the old prompts (run 1, 108 tasks, complete)

Both folders have `zero`, cypher v1/v2/v3, lines v1/v2/v3 and triples_v2 with thinking. `zero_triples` (v1) ran only with
the new definitions; thinking off only with the old ones, on `zero` and cypher (5 gemma cypher_v3 rows missing).
`zero_entityinfo` never ran.
1 run each: differences of ±0.05 are within noise.

- Old definitions (F1): deepseek `zero` 0.213, cypher 0.216 / 0.280 / 0.311 (v3 vs zero: 95% [+0.006, +0.197]),
  triples_v2 0.241, lines +0.04 at most: the gain needs Cypher and the newer SYSTEM text. gemma within ±0.03 of `zero`
  (0.205). gpt-oss: nothing beats `zero` (0.280). Thinking hurts gemma on `zero` (0.288 → 0.205) and helps deepseek.
- New vs old definitions: gemma better on 7 of 8 prompts (+0.016 to +0.072), deepseek about the same (cypher_v3 0.311 →
  0.240), gpt-oss worse on 6 of 8. Details: `strategy_a_albert_notes_v2/comparison_with_old_definitions.md`.
- 91 old `zero` rows under `-think` ids (no `-low`) are a first test: ignore them.

## Context builder (`context builder/`)

`build_context_by_ids.py` exports context(n) from Neo4j (52,944 nodes, ~1.5 min). Run it from that folder with Neo4j
stopped (it starts and stops the DBMS itself):

```bash
../.venv/bin/python build_context_by_ids.py configs/airports.json --node-ids configs/airportsnodes_ids.txt --max-hops 3
```

The root column is `node_id` (`rootId` in the old zip). The Neo4j password in its `configs/*.json` was pushed; the user
accepts it (local test DB).
