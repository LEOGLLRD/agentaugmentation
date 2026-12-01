# CLAUDE.md

Work in progress: measure the impact of new prompts on Strategy A, with the rest of the pipeline kept as in the
paper (tasks, parsing, scoring). Models run on the Albert API (DINUM, OpenAI-compatible).

## Rules

- Do not modify `src/strategy_a/runner.py`, `cli.py` or `config.py`.
- Do not edit `paper_input()` or `render_known()` in `src/strategy_a/templates.py`: they write the input of the
  paper's prompts and of the `zero` baseline. New wordings go in template files (`PAPER_INPUT` and related sections).
- Do not edit `templates/figure2/` (the paper's prompts).
- Never edit a prompt file that has runs: a finished run is keyed by (task_id, model id, variant id, run_index), not
  by the prompt text or the params. A new wording means a new file (`name.vN.txt`) and a new variant id; changed
  model settings mean a new model id.
- `.env.example` is tracked by git and stays the template (`NEO4J_PASSWORD=change-me`). Real passwords live only in
  `.env` (git-ignored, loaded by the CLIs). Never write a real password into `.env.example`.
- The Albert key is in the `ALBERT_KEY` env var. Never write it into files or outputs.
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
  against `zero`.
- Tests: `.venv/bin/python -m pytest -q tests`.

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

## Notes

- `leo's readme.md` is the user's own notes. Update it when the setup changes, but these rules don't depend on it.
- In the shell, `rm` is aliased to `rm -i`.
