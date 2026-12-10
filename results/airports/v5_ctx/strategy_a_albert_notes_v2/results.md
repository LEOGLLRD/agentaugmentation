# Strategy A on Albert: property definitions v2, run 1 on the 108 tasks

Prompts with the new property definitions (`data/property_notes/airports.v2.yaml`), config
`strategy_a_v5_ctx_albert_think_108_notes_v2.yaml`. Run 1 only, scored per run (no vote over runs). Raw output:
`results.txt` (`score_albert.py --no-ci`, so no 95% ranges and no P(better)). Thinking on for the 3 models
(gpt-oss always thinks, effort low). Complete since 2026-12-09: the failed calls of the first run (Albert rate limit)
were all run again (`--retry-failed`).

## Scores

| Model | Prompt | n | Correct | Wrong | No answer | F1 | Precision | No-answer rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| deepseek-v4-flash-think-low | zero | 108 | 15 | 17 | 76 | 0.214 | 0.469 | 0.704 |
| deepseek-v4-flash-think-low | zero_cypher | 108 | 19 | 17 | 72 | 0.264 | 0.528 | 0.667 |
| deepseek-v4-flash-think-low | zero_cypher_v2 | 108 | 18 | 12 | 78 | 0.261 | 0.600 | 0.722 |
| deepseek-v4-flash-think-low | zero_cypher_v3 | 108 | 18 | 24 | 66 | 0.240 | 0.429 | 0.611 |
| deepseek-v4-flash-think-low | zero_lines | 108 | 19 | 20 | 69 | 0.259 | 0.487 | 0.639 |
| deepseek-v4-flash-think-low | zero_lines_v2 | 108 | 19 | 23 | 66 | 0.253 | 0.452 | 0.611 |
| deepseek-v4-flash-think-low | zero_lines_v3 | 108 | 20 | 16 | 72 | 0.278 | 0.556 | 0.667 |
| deepseek-v4-flash-think-low | zero_triples | 108 | 18 | 17 | 73 | 0.252 | 0.514 | 0.676 |
| deepseek-v4-flash-think-low | zero_triples_v2 | 108 | 16 | 12 | 80 | 0.235 | 0.571 | 0.741 |
| gemma4-31b-think-low | zero | 108 | 19 | 19 | 70 | 0.260 | 0.500 | 0.648 |
| gemma4-31b-think-low | zero_cypher | 108 | 18 | 28 | 62 | 0.234 | 0.391 | 0.574 |
| gemma4-31b-think-low | zero_cypher_v2 | 108 | 20 | 24 | 64 | 0.263 | 0.455 | 0.593 |
| gemma4-31b-think-low | zero_cypher_v3 | 108 | 21 | 32 | 55 | 0.261 | 0.396 | 0.509 |
| gemma4-31b-think-low | zero_lines | 108 | 19 | 33 | 56 | 0.238 | 0.365 | 0.519 |
| gemma4-31b-think-low | zero_lines_v2 | 108 | 22 | 36 | 50 | 0.265 | 0.379 | 0.463 |
| gemma4-31b-think-low | zero_lines_v3 | 108 | 22 | 36 | 50 | 0.265 | 0.379 | 0.463 |
| gemma4-31b-think-low | zero_triples | 108 | 19 | 37 | 52 | 0.232 | 0.339 | 0.481 |
| gemma4-31b-think-low | zero_triples_v2 | 108 | 19 | 25 | 64 | 0.250 | 0.432 | 0.593 |
| gpt-oss-120b | zero | 108 | 18 | 13 | 77 | 0.259 | 0.581 | 0.713 |
| gpt-oss-120b | zero_cypher | 108 | 13 | 21 | 74 | 0.183 | 0.382 | 0.685 |
| gpt-oss-120b | zero_cypher_v2 | 108 | 14 | 16 | 78 | 0.203 | 0.467 | 0.722 |
| gpt-oss-120b | zero_cypher_v3 | 108 | 14 | 19 | 75 | 0.199 | 0.424 | 0.694 |
| gpt-oss-120b | zero_lines | 108 | 16 | 19 | 73 | 0.224 | 0.457 | 0.676 |
| gpt-oss-120b | zero_lines_v2 | 108 | 14 | 17 | 77 | 0.201 | 0.452 | 0.713 |
| gpt-oss-120b | zero_lines_v3 | 108 | 15 | 15 | 78 | 0.217 | 0.500 | 0.722 |
| gpt-oss-120b | zero_triples | 108 | 18 | 12 | 78 | 0.261 | 0.600 | 0.722 |
| gpt-oss-120b | zero_triples_v2 | 108 | 17 | 15 | 76 | 0.243 | 0.531 | 0.704 |

## Difference with the baseline `zero`

F1(prompt) − F1(zero) on the same tasks.

| Prompt | deepseek-v4-flash-think-low | gemma4-31b-think-low | gpt-oss-120b |
|---|---:|---:|---:|
| zero_cypher | +0.050 | −0.027 | −0.076 |
| zero_cypher_v2 | +0.047 | +0.003 | −0.056 |
| zero_cypher_v3 | +0.026 | +0.001 | −0.060 |
| zero_lines | +0.044 | −0.023 | −0.035 |
| zero_lines_v2 | +0.039 | +0.005 | −0.058 |
| zero_lines_v3 | +0.063 | +0.005 | −0.042 |
| zero_triples | +0.037 | −0.029 | +0.002 |
| zero_triples_v2 | +0.021 | −0.010 | −0.016 |

## Reading

- **deepseek:** every prompt beats `zero` (+0.02 to +0.06), best `zero_lines_v3` (0.278).
- **gemma:** no prompt differs from `zero` by more than 0.03.
- **gpt-oss:** no prompt beats `zero`; `zero_triples` is level (+0.002), the others are 0.016 to 0.076 lower.

## Notes

- 1 run, 108 tasks per score, no confidence ranges: differences of ±0.05 are within noise.
- No failed calls left (`api_error`, `timeout`): 2,913 runs `ok`.
- deepseek: 3 runs cut off by the token limit (16,384), counted as no answer: 1 each on zero, zero_cypher_v3 and
  zero_lines.
- With the old definitions (6 properties only), F1 on zero was 0.213 (deepseek), 0.205 (gemma) and 0.280 (gpt-oss).
  Comparison prompt by prompt: `comparison_with_old_definitions.md`.
