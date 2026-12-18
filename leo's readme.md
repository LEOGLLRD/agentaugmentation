# Leo's notes: Strategy A with new prompts on Albert

Goal: measure the impact of new prompts (wording, and how the properties and the context are written) with
Strategy A, as close as possible to the original pipeline. Everything else (tasks, parsing, scoring) is unchanged.

## Where things are

| What | Where |
|---|---|
| My config (Albert models, my prompts), 243 tasks | `configs/strategy_a_v5_ctx_albert.yaml` |
| The same on the paper's 108 tasks | `configs/strategy_a_v5_ctx_albert_108.yaml` (same results files) |
| The 108 tasks with thinking ON (effort low) for the 3 models: **the one to use now** | `configs/strategy_a_v5_ctx_albert_think_108.yaml` (same results files) |
| The 108 tasks of the paper (resampled by difficulty) | `tasks/airports/v5_ctx_resampled108/` (ids from `data/new-diff-airports_ressampled.csv`) |
| My prompts | `templates/custom/` (example: `zero_entityinfo.v1.txt`) |
| The paper's 9 prompts (do not edit) | `templates/figure2/` |
| How `{paper_input}` and `{known_properties}` are built | `src/strategy_a/templates.py`: `paper_input()`, `render_known()`, and the template sections below |
| My results | `results/airports/v5_ctx/strategy_a_albert/` (`results.csv`, `runs.jsonl`, `cache/`) |
| The paper's results, to compare with | `results/airports/v5_ctx/strategy_a/` |

## Running

The environment is `.venv/` (made with `uv`), not `venv/` as in the main README. To set it up, from the repo root
(no `uv.lock`: installed from `pyproject.toml`, in editable mode):

```bash
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -e ".[api,local,dev]"
.venv/bin/strategy-a check --config configs/strategy_a_v5_ctx_albert_think_108.yaml    # to check the install
```

`api` has the `openai` SDK (needed for Albert), `tiktoken` and `ecologits`; `local` the tokenizers (and codecarbon);
`dev` pytest. Add `agent` (Strategy B) or `reports` (notebooks) if needed. Install another package with
`uv pip install --python .venv/bin/python <package>`.

```bash
.venv/bin/strategy-a check  --config configs/strategy_a_v5_ctx_albert.yaml --ping     # key, models, templates
.venv/bin/strategy-a render --config configs/strategy_a_v5_ctx_albert.yaml --variant zero_entityinfo   # prompt, no call
.venv/bin/strategy-a run    --config configs/strategy_a_v5_ctx_albert.yaml --models albert-gemma4-31b --templates zero_entityinfo --limit 5 --runs 1
.venv/bin/strategy-a run    --config configs/strategy_a_v5_ctx_albert.yaml                # everything (243 tasks x 3 runs)
```

Test on the paper's 108 tasks, baseline against a new prompt (108 tasks x 2 prompts x 3 models = 648 calls per run):

```bash
.venv/bin/strategy-a run --config configs/strategy_a_v5_ctx_albert_108.yaml --templates zero,zero_cypher --runs 1
.venv/bin/strategy-a run --config configs/strategy_a_v5_ctx_albert_108.yaml --templates zero,zero_cypher   # then 3 runs, as in the paper
```

Use the 108 tasks rather than `--limit 100`: the task file is sorted, and its first 100 tasks have no
high-centrality node. The 108-task config writes to the same results files as the 243-task one, so a run done on
one is not redone on the other.

Useful filters: `--models a,b`, `--templates t1,t2`, `--limit N` (first N tasks), `--runs N`, `--task ID` (render).

To launch a run on a distant server and be able to close the terminal (`nohup`; the messages go to a log file in the
home folder). Here, our tasks with 4 levels, all 28 prompts with the definitions v4 (4480 runs):

```bash
nohup .venv/bin/strategy-a run --config configs/strategy_a_4_levels_40_albert_think_renamed_notes_v4.yaml --runs 1 > ~/4_levels_40_v4.log 2>&1 &
tail -f ~/4_levels_40_v4.log              # follow the messages (Ctrl-C only stops tail, not the run)
pgrep -af "strategy-a run"             # is it still running?
pkill -INT -f "strategy-a run"         # stop it (stops every strategy-a run of the user)
```

Finished runs are saved: launch the same command again to continue. Never launch it twice at the same time.

To see the progress on a distant server once the script is launched (number of runs done so far; use the
`output_dir` of the config that runs):

```bash
tail -n +2 results/airports/v5_ctx/strategy_a_albert_notes_v2/results.csv | wc -l
```


Compute the results : 

```bash
.venv/bin/python scripts/analyze_results/score_albert.py --all zero_cypher zero_cypher_v2 zero_cypher_v3 zero_triples_v2 | tee results_all_run1.txt
.venv/bin/python scripts/analyze_results/score_albert.py --no-ci zero_lines     # no 95% ranges and no P(better): ~1 s instead of minutes
.venv/bin/python scripts/analyze_results/score_albert.py --no-ci --dir results/airports/v5_ctx/strategy_a_albert_renamed   # the 50 tasks, every prompt
.venv/bin/python scripts/analyze_results/score_albert.py --no-ci --dir results/airports/easy_hard_20/strategy_a_albert_renamed_20_easy_hard   # our easy / hard tasks
.venv/bin/python scripts/analyze_results/score_albert.py --no-ci --dir results/airports/easy_medium_hard_30/strategy_a_albert_renamed_30_easy_medium_hard   # our easy / medium / hard tasks
.venv/bin/python scripts/analyze_results/score_albert.py --no-ci --dir results/airports/easy_medium-easy_medium-hard_hard_40/strategy_a_albert_renamed_notes_v2   # our 4 levels
.venv/bin/python scripts/analyze_results/score_albert.py --no-ci --tasks tasks/airports/v5_ctx_resampled50   # the 108 results, on the 50 tasks only
```

It works with any task set: by default it takes the tasks the results were run on (from `run_manifest.json`), or the
ones given with `--tasks`. Without prompt names, it scores every prompt. Each prompt is compared with `zero`, or with
`zero_v0` in the folders without `zero`.

How the scores are computed (`metrics()` in `src/evaluation/taskset.py`; every script uses the same formulas). Each
run's answer for the hidden property gets one outcome:
- `correct`: the value matches the true value (`matches_standard` in `src/evaluation/dolap.py`: numbers within a
  tolerance, a lone coordinate within ±0.1, `location` under 10 km, text overlapping both ways);
- `wrong`: a value was given but doesn't match;
- `abstained`: no value (`null`, or a marker like "unknown"). Runs with no answer count here too: truncated runs
  (`system_stop` in the extended results) and failed calls (`api_error`, `timeout`).

With c correct, w wrong, a abstained and n = c + w + a (1 hidden property per task, run 1 only):
- precision = c / (c + w): only the answers given, abstentions left out;
- recall = c / n: an abstention counts as a miss, like a wrong answer;
- F1 = 2PR / (P + R) = 2c / (2c + 2w + a).

A correct answer is a true positive. An abstention is a false negative. A wrong answer is both a false negative (the
value wasn't found) and a false positive (a wrong value was given), so in F1 it costs twice as much as an abstention.
Each run is scored on its own (no vote over the 3 runs as in the paper).

Extended results (one row per run: given and hidden properties, prediction, outcome, prompt text). Writes
`results_extended.csv` next to `results.csv`, and doesn't change `results.csv` or `runs.jsonl`. Re-run it after new
runs. Columns:
- `task_id`, `run_index`: the task and the run number (1, 2 or 3);
- `g_own`: given properties of the airport itself, each with its name, value, type of the node or edge holding it
  (`Airport`, `City`, `Country`, `ROUTE_TO`, `PASSENGERS`) and that element's id;
- `g_context`: given properties from the context (other nodes and edges around the airport), same format;
- `h`: the hidden property to find, same format, with the true value (always 1, on the airport);
- `diff`: difficulty of the task (`condDiffMeasure` in `data/airport new diff.csv`; empty = no value for this task).
  For the easy / hard tasks: 0 = easy, 10 = hard;
- `prediction`: the model's value (`null` = no answer);
- `outcome`: `correct`, `wrong`, `abstained`, or `system_stop` when the run was cut off by the token limit (status
  `truncated`). `system_stop` is only in this file: `score_albert.py` still counts these runs as `abstained`;
- `strategy`, `model`: the prompt id (only this file renames it: `results.csv` still calls it `variant`), the model id;
- `status`: `ok`, `truncated`, `parse_error`, `api_error` or `timeout`;
- `prompt`: the full text sent (SYSTEM part, then USER part).

```bash
.venv/bin/python scripts/analyze_results/extend_results.py
.venv/bin/python scripts/analyze_results/extend_results.py --dir results/airports/v5_ctx/strategy_a_albert_notes_v2   # another results folder
.venv/bin/python scripts/analyze_results/extend_results.py --dir results/airports/easy_hard_20/strategy_a_albert_renamed_20_easy_hard --tasks tasks/airports/easy_hard_20   # our easy / hard tasks
.venv/bin/python scripts/analyze_results/extend_results.py --dir results/airports/easy_medium_hard_30/strategy_a_albert_renamed_30_easy_medium_hard --tasks tasks/airports/easy_medium_hard_30   # our easy / medium / hard tasks
.venv/bin/python scripts/analyze_results/extend_results.py --dir results/airports/easy_medium-easy_medium-hard_hard_40/strategy_a_albert_renamed_notes_v2 --tasks tasks/airports/easy_medium-easy_medium-hard_hard_40   # our 4 levels
```

Figures from the extended results (run `extend_results.py` first). Same selection as `score_albert.py`: 108 tasks,
run 1, thinking models (`--all` adds the 2 without thinking). Writes in `<results folder>/figures/`:
- `f1.png`: F1 and precision per prompt (2 bars), one panel per model, dashed / dotted lines = F1 / precision on
  `zero`. Precision = c / (c + w), on answered tasks only. Same F1 and precision as `score_albert.py`. The F1 label
  gives the share of failed calls; "all calls failed" means nothing to score;
- `outcomes.png`: share of correct / wrong / abstained / system_stop / failed call (`api_error` or `timeout`).

Every figure script (this one and the 2 compare scripts below) also writes a `.svg` next to each `.png`: a vector
image, sharp at any size in PowerPoint (Insert > Pictures).

```bash
.venv/bin/python scripts/analyze_results/plot_results.py                                   # every prompt
.venv/bin/python scripts/analyze_results/plot_results.py zero zero_cypher_v3 zero_lines_v3 # only these prompts
.venv/bin/python scripts/analyze_results/plot_results.py --dir results/airports/v5_ctx/strategy_a_albert_notes_v2
```

Split by difficulty: `--split each` makes one group per value of the `diff` column (diff = 0, diff = 5, diff = 10: for our
easy / medium / hard tasks). Otherwise, `--split` takes one or several values of `diff` (a task equal to a value goes in the
group below it). Each group has its own `f1` and `outcomes` figures (`outcomes_diff_le5`, `outcomes_diff_gt5`...), and
`overview_diff` puts the groups side by side, per model. Tasks without a `diff` are left out; a group without any
correct answer has no `f1` figure. In a folder without `zero`, the lines are for `zero_v0`.

```bash
.venv/bin/python scripts/analyze_results/plot_results.py --dir results/airports/easy_hard_20/strategy_a_albert_renamed_20_easy_hard --split 5
.venv/bin/python scripts/analyze_results/plot_results.py --dir results/airports/easy_medium_hard_30/strategy_a_albert_renamed_30_easy_medium_hard --split each   # diff = 0, 5, 10
.venv/bin/python scripts/analyze_results/plot_results.py --dir results/airports/easy_medium-easy_medium-hard_hard_40/strategy_a_albert_renamed_notes_v2 --split each   # diff = 0, 3, 7, 10
.venv/bin/python scripts/analyze_results/plot_results.py --dir results/airports/v5_ctx/strategy_a_albert_renamed --split 0,3,6   # <= 0, 0 to 3, 3 to 6, > 6
```

Compare 2 results folders (2 configs), from their extended results (run `extend_results.py` on both first). Paired on
the same tasks, for the model x prompt pairs both folders have (same ids needed: `zero` and `zero_v0` are not paired).
Works with any task set; `--tasks FOLDER` keeps only the tasks of a task set. Prints a table: F1 of A and B and the difference
(B - A); the same F1 on the tasks where both runs succeeded (`_ok` columns: failed calls on one side don't bias it);
precision; share of failed calls. Writes the figure `<B>/figures/compare_<A folder name>.png` (F1 on top, precision
below), and the 2 parts alone: `compare_<A folder name>_f1.png`, `compare_<A folder name>_precision.png`.

```bash
.venv/bin/python scripts/analyze_results/compare_results.py results/airports/v5_ctx/strategy_a_albert results/airports/v5_ctx/strategy_a_albert_notes_v2
.venv/bin/python scripts/analyze_results/compare_results.py <A> <B> zero zero_lines_v3   # only these prompts; --all adds the models without thinking
.venv/bin/python scripts/analyze_results/compare_results.py <A> <B> --name-a "old definitions" --name-b "new definitions"   # names shown instead of the folder names
.venv/bin/python scripts/analyze_results/compare_results.py <A> <B> --tasks tasks/airports/v5_ctx_resampled50   # only the 50 tasks
```

Compare the outcomes of 2 results folders (same selection and options as `compare_results.py`, `--name-a/--name-b`
and `--tasks` included). Prints the count of
each outcome (correct, wrong, abstained, system_stop, failed call) in A and B and the difference, then what happened
to each task from A to B (kept correct, gained, lost, other change, unchanged). Writes the figure
`<B>/figures/compare_outcomes_<A folder name>.png` (outcome shares, A bar above B bar).

```bash
.venv/bin/python scripts/analyze_results/compare_outcomes.py results/airports/v5_ctx/strategy_a_albert results/airports/v5_ctx/strategy_a_albert_notes_v2
```

### Property definitions v2

`data/property_notes/airports.yaml` keeps the original 6 definitions (all runs so far use it: don't change it).
The new definitions go in `data/property_notes/airports.v2.yaml` (one key per property, to fill in). They are used
only by `configs/strategy_a_v5_ctx_albert_think_108_notes_v2.yaml`, a copy of the think_108 config with its own
results folder `results/airports/v5_ctx/strategy_a_albert_notes_v2/`. Every prompt shows the definitions, so `zero`
has to be run there too. While a definition is empty, every `strategy-a` command on that config stops with a config
error.

```bash
.venv/bin/strategy-a run --config configs/strategy_a_v5_ctx_albert_think_108_notes_v2.yaml --templates zero,zero_cypher_v3 --runs 1
.venv/bin/python scripts/analyze_results/score_albert.py --dir results/airports/v5_ctx/strategy_a_albert_notes_v2 zero_cypher_v3
```

## Albert API

- Albert is OpenAI-compatible: the config uses `provider: openai` with
  `base_url: https://albert.api.etalab.gouv.fr/v1`. No Ollama is needed.
- The key is read from `ALBERT_KEY`, exported in `~/.bashrc` (`api_key_env: ALBERT_KEY`). No `.env` needed for it.
- Models (same as in the paper, except gpt-oss-20b, which Albert does not have; skipped for now):

| Config id | Albert model |
|---|---|
| `albert-gpt-oss-120b` | `gpt-oss-120b` (reasoning effort `low`, as in the paper) |
| `albert-gemma4-31b` | `gemma-4-31b-it` |
| `albert-deepseek-v4-flash` | `deepseek-v4-flash-0731` (the paper used v4.1 on Ollama); reasoning off with `params: {extra: {extra_body: {chat_template_kwargs: {thinking: false}}}}` (~300 output tokens -> 10) |

Thinking as in the paper: only gpt-oss thinks (it cannot be turned off; effort `low`). Gemma and deepseek do not.
The thinking text is in `runs.jsonl` (`calls[].response.raw.choices[0].message.reasoning`); Albert does not count
thinking tokens apart, so `tokens_reasoning` stays empty and they are inside `tokens_out`.

- List the models the key can use:
  `curl -s -H "Authorization: Bearer $ALBERT_KEY" https://albert.api.etalab.gouv.fr/v1/models`

## Adding a prompt

1. Copy a prompt from `templates/figure2/` (or `templates/custom/zero_entityinfo.v1.txt`) to `templates/custom/`,
   named `name.v1.txt`.
2. Edit it, and add one line in the config:
   `- {id: name, file: templates/custom/name.v1.txt, output: csv}`
3. Check it with `strategy-a render ... --variant name`, then run it.

**Never edit a prompt file after running it.** A finished run is identified by (task, model, id, run number) only,
not by the prompt text: an edited file would keep the old answers. A new wording = a new file (`name.v2.txt`) and
a new id.

A template file has these sections:

```
### SYSTEM      system message
### USER        user message
### EXAMPLE     (optional) how one few-shot example is written
```

Placeholders in SYSTEM / USER: `{paper_input}` (the node in the paper's format), `{known_properties}` (G as a list),
`{node_type}`, `{properties_csv}` / `{target_properties}` (the hidden property), `{output_format}`,
`{property_notes}`, `{examples}` (few-shot, with `n_examples: [1, 3, 5]` in the config). A template needs one input
(`paper_input` or `known_properties`), one target and one output format.

## Changing how the properties and the context are written

Done in the prompt file itself, with optional sections after `### USER`. A file without these sections writes
`{paper_input}` and `{known_properties}` exactly as in the paper, so the paper's prompts are not affected.

| Section | What it defines | Default |
|---|---|---|
| `### PAPER_INPUT` | the whole `{paper_input}` block, with `{own_properties}`, `{context_properties}`, `{node_type}` | the paper's `paper_input()` |
| `### OWN_PROPERTY` | one property of the node itself | `- {property}: {value}` |
| `### CONTEXT_PROPERTY` | one context property | `- {label}: {value}` |
| `### KNOWN_PROPERTY` | one property in `{known_properties}` (also used by the few-shot examples) | the built-in list / JSON |
| `### OWN_SEPARATOR`, `CONTEXT_SEPARATOR`, `KNOWN_SEPARATOR` | text between two properties (`\n` = line break) | line break |
| `### NO_OWN`, `### NO_CONTEXT` | text when there is none | `none` |

OWN/CONTEXT/KNOWN_PROPERTY sections are only used inside PAPER_INPUT (or with `{known_properties}`).

Placeholders for one property:

| Placeholder | Example |
|---|---|
| `{property}` | `cpi` |
| `{value}` | `110.62` |
| `{element}` | `Country` (node or relationship type) |
| `{path}` | `Airport-[OF]->City-[IN]->Country` |
| `{label}` | `Country (path: Airport-[OF]->City-[IN]->Country) cpi` |
| `{relationships}` | `OF, IN` |
| `{kind}` | `node` or `edge` |
| `{entry}` | `['node', ['OF', 'IN'], 'Country', 'cpi', 110.62]` (the published format) |
| `{node_type}` | `Airport` |
| `{value_literal}` | `"Italy"`, `110.62` (text quoted, for Cypher / JSON) |
| `{cypher}` | `(n:Airport)-[:OF]->(:City)-[:IN]->(:Country {cpi: 110.62})`, `(n:Airport)<-[:ROUTE_TO {airline: "AA"}]-()` |
| `{triples}` | `(this Airport, OF, a City), (that City, IN, a Country), (that Country, cpi, 110.62)` |

Ready-made formats in `templates/custom/` (all with the SYSTEM text of the paper's zero-shot prompt, so only the
input changes):

| Config id | How G is written |
|---|---|
| `zero` | the paper's prompt, unchanged (baseline, `templates/figure2/zero.v2.txt`) |
| `zero_entityinfo` | the paper's format, "input:" replaced by "Information coming from the entity itself:" |
| `zero_lines` | one line per property: `- the Country reached by OF, IN has cpi = 110.62` |
| `zero_cypher` | Cypher: `(n:Airport {iata: "LYS"})` then one pattern per context property |
| `zero_triples` | triples: `(this Airport, iata, LYS)` then one line of triples per context property |
| `zero_triples_v2` | the same triples, with the SYSTEM text of `zero_cypher_v3` adapted to triples |

Cypher (`zero_cypher.v1.txt`), the own properties gathered in one node pattern:

```
### PAPER_INPUT
The entity to complete is the node n. What is known about n and its neighbourhood in the graph, as Cypher patterns:

(n:{node_type} {{{own_properties}}})
{context_properties}
### OWN_PROPERTY
{property}: {value_literal}
### OWN_SEPARATOR
, 
### NO_OWN

### CONTEXT_PROPERTY
{cypher}
### NO_CONTEXT

```

`{{` and `}}` are literal braces. Output on a task:

```
(n:Airport {country: "Italy", icao: "LIBG"})
(n:Airport)-[:OF]->(:City)-[:IN]->(:Country {code: "IT"})
(n:Airport)-[:OF]->(:City {country: "Italy"})
```

Triples (`zero_triples.v1.txt`): `OWN_PROPERTY` and `CONTEXT_PROPERTY` are both `{triples}`. Output:

```
(this Airport, country, Italy)
(this Airport, OF, a City), (that City, IN, a Country), (that Country, code, IT)
(this Airport, OF, a City), (that City, country, Italy)
```

Note: the sentence at the top of PAPER_INPUT is part of the format; to compare formats only, keep it the same
across templates, or keep it out.

Example (`templates/custom/zero_entityinfo.v1.txt`): the paper's input with "input:" replaced by
"Information coming from the entity itself:".

```
### USER
{paper_input}
### PAPER_INPUT
Here is the entity extracted from the database that you should seek information about:

Information coming from the entity itself: {own_properties}

Here are some relationships and relationships information about this property in the graph: [{context_properties}].
### OWN_PROPERTY
{property}:{value}
### OWN_SEPARATOR
,
### CONTEXT_PROPERTY
{entry}
### CONTEXT_SEPARATOR
, 
### NO_CONTEXT
NO_CONTEXT_ADDED
```

Another idea, one line per property:

```
### PAPER_INPUT
The {node_type}:
{own_properties}

Its neighbourhood in the graph:
{context_properties}
### OWN_PROPERTY
- {property}: {value}
### CONTEXT_PROPERTY
- {element}.{property} = {value} (reached by {relationships})
```

A mistake in a section (unknown placeholder, section that does not apply, no `{paper_input}`) stops the run with
an error. Tests: `.venv/bin/python -m pytest -q tests`.

## Watch out / To do

- Two different tasks can have exactly the same prompt (e.g. two French airports whose only given property is
  France's `labor_participation`): the second answer then comes from the cache. This is also true in the paper.
- (After) Test running several times the runs --> Modify the score_albert.py script to use vote system.
- (Idea) Add a tag to the models (e.g. `same_as: gemma-4-31b`): when the same model runs on two APIs under two ids
  (each API has its own `base_url`, so its own id), the tag would say they are technically the same model, so that
  scoring can pool or compare their runs.
