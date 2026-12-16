# Property definitions v2 vs the original definitions (Strategy A on Albert, run 1, 108 tasks)

- **Old definitions:** `data/property_notes/airports.yaml`, 6 properties defined. Results in
  `results/airports/v5_ctx/strategy_a_albert/`.
- **New definitions:** `data/property_notes/airports.v2.yaml`, all 66 properties defined. Results in
  `results/airports/v5_ctx/strategy_a_albert_notes_v2/`.

Only the definitions differ: same tasks, same prompts, same models (thinking on, effort low). Each run is scored on
its own (no vote over runs). These are the model × prompt pairs that ran with both versions. No failed calls on
either side (updated 2026-12-09: Cypher v1/v2 with the old definitions added for gemma and deepseek).
Precision = correct / (correct + wrong).

## F1 and precision

| Model | Prompt | F1 old | F1 new | Difference | Precision old | Precision new |
|---|---|---:|---:|---:|---:|---:|
| gemma4-31b-think-low | zero | 0.205 | 0.260 | +0.055 | 0.395 | 0.500 |
| gemma4-31b-think-low | zero_cypher | 0.237 | 0.234 | −0.003 | 0.409 | 0.391 |
| gemma4-31b-think-low | zero_cypher_v2 | 0.191 | 0.263 | +0.072 | 0.306 | 0.455 |
| gemma4-31b-think-low | zero_cypher_v3 | 0.206 | 0.261 | +0.054 | 0.340 | 0.396 |
| gemma4-31b-think-low | zero_lines | 0.191 | 0.237 | +0.046 | 0.306 | 0.365 |
| gemma4-31b-think-low | zero_lines_v2 | 0.230 | 0.265 | +0.035 | 0.333 | 0.379 |
| gemma4-31b-think-low | zero_lines_v3 | 0.226 | 0.265 | +0.039 | 0.317 | 0.379 |
| gemma4-31b-think-low | zero_triples_v2 | 0.234 | 0.250 | +0.016 | 0.391 | 0.432 |
| deepseek-v4-flash-think-low | zero | 0.213 | 0.214 | +0.002 | 0.455 | 0.469 |
| deepseek-v4-flash-think-low | zero_cypher | 0.216 | 0.264 | +0.048 | 0.400 | 0.528 |
| deepseek-v4-flash-think-low | zero_cypher_v2 | 0.280 | 0.261 | −0.019 | 0.500 | 0.600 |
| deepseek-v4-flash-think-low | zero_cypher_v3 | 0.311 | 0.240 | −0.071 | 0.575 | 0.429 |
| deepseek-v4-flash-think-low | zero_lines | 0.250 | 0.259 | +0.009 | 0.500 | 0.487 |
| deepseek-v4-flash-think-low | zero_lines_v2 | 0.257 | 0.253 | −0.003 | 0.475 | 0.452 |
| deepseek-v4-flash-think-low | zero_lines_v3 | 0.252 | 0.278 | +0.026 | 0.514 | 0.556 |
| deepseek-v4-flash-think-low | zero_triples_v2 | 0.241 | 0.235 | −0.006 | 0.515 | 0.571 |
| gpt-oss-120b | zero | 0.280 | 0.259 | −0.021 | 0.571 | 0.581 |
| gpt-oss-120b | zero_cypher | 0.210 | 0.183 | −0.027 | 0.429 | 0.382 |
| gpt-oss-120b | zero_cypher_v2 | 0.255 | 0.203 | −0.052 | 0.545 | 0.467 |
| gpt-oss-120b | zero_cypher_v3 | 0.268 | 0.199 | −0.070 | 0.488 | 0.424 |
| gpt-oss-120b | zero_lines | 0.262 | 0.224 | −0.038 | 0.514 | 0.457 |
| gpt-oss-120b | zero_lines_v2 | 0.240 | 0.201 | −0.039 | 0.429 | 0.452 |
| gpt-oss-120b | zero_lines_v3 | 0.199 | 0.217 | +0.019 | 0.424 | 0.500 |
| gpt-oss-120b | zero_triples_v2 | 0.210 | 0.243 | +0.033 | 0.429 | 0.531 |

Figures: `figures/compare_strategy_a_albert.png` (F1 and precision) and
`figures/compare_outcomes_strategy_a_albert.png` (outcomes), made by `scripts/analyze_results/compare_results.py` and
`scripts/analyze_results/compare_outcomes.py`.

## Reading

- **gemma:** better with the new definitions on 7 of 8 prompts (+0.016 to +0.072), with a higher precision each
  time; `zero_cypher` is unchanged (−0.003). It's the only consistent effect.
- **deepseek:** no change (within ±0.03), except `zero_cypher` (+0.048) and `zero_cypher_v3`, which drops from
  0.311 to 0.240. The gain of `zero_cypher_v3` over `zero` seen with the old definitions does not hold up.
- **gpt-oss:** worse on `zero`, Cypher v1/v2/v3 and lines v1/v2 (−0.02 to −0.07), better on `zero_lines_v3` (+0.019)
  and `zero_triples_v2` (+0.033).

## Limits

- 1 run, 108 tasks per score, no confidence ranges: differences of ±0.05 are within noise.
- deepseek has a few runs cut off by the token limit on both sides (counted as no answer): 3 with the new
  definitions, 7 with the old ones.
