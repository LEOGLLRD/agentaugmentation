10 easy, 10 hard tasks. The airports are drawn at random, one per country in each level.
Levels with the same possible airports (easy and hard) use the same ones.
H = the properties of the airport to find, G = the given properties:
- `level` = easy, `diff` = 0. H: `name`. G: the airport's IATA code.
- `level` = hard, `diff` = 10. H: `name`. G: the region (continent) of the airport's country. Only 5 values, so several tasks have the same input.

`diff` is set by hand, not computed. Built by
`scripts/make_tasks/build_easy_hard_tasks.py --levels easy hard --per-level 10 --seed 0`.
