10 easy, 10 medium-easy, 10 medium-hard, 10 hard tasks. The airports are drawn at random, one per country in each level.
Levels with the same possible airports use the same ones.
H = the properties to find, G = the given properties:
- `level` = easy, `diff` = 0. H: `Airport.name`. G: the airport's IATA code --> identifier.
- `level` = medium-easy, `diff` = 3. H: `Country.armed_forces`. G: the airport's name. The model has to find its country, then the armed forces of this country.
- `level` = medium-hard, `diff` = 7. H: `Airport.name`. G: the airport's number of commercial flights and the armed forces of its country. Only European airports have a number of commercial flights, so this level has its own airports. --> should be findable but hard ?
- `level` = hard, `diff` = 10. H: `Airport.name`. G: the region (continent) of the airport's country. Only 5 values, so several tasks have the same input --> should abstain

`diff` is set by hand, not computed. Built by
`scripts/make_tasks/build_easy_hard_tasks.py --levels easy medium-easy medium-hard hard --per-level 10 --seed 0`.
