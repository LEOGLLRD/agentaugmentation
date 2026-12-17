10 easy, 10 hard tasks. The airports are drawn at random, one per country in each level.
Levels with the same possible airports use the same ones.
H = the properties to find, G = the given properties:
- `level` = easy, `diff` = 0. H: `Airport.name`. G: the airport's IATA code --> identifier.
- `level` = hard, `diff` = 10. H: `Airport.name`. G: the region (continent) of the airport's country. Only 5 values, so several tasks have the same input --> should abstain

`diff` is set by hand, not computed. Built by
`scripts/make_tasks/build_easy_hard_tasks.py --levels easy hard --per-level 10 --seed 0`.
