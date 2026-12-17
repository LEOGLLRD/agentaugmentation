10 easy, 10 medium, 10 hard tasks. The airports are drawn at random, one per country in each level.
Levels with the same possible airports (easy and hard) use the same ones.
H = the properties of the airport to find, G = the given properties:
- `level` = easy, `diff` = 0. H: `name`. G: the airport's IATA code.
- `level` = medium, `diff` = 5. H: `name`. G: the airport's number of commercial flights and the armed forces of its country. Only European airports have a number of commercial flights, so this level has its own airports.
- `level` = hard, `diff` = 10. H: `name`. G: the region (continent) of the airport's country. Only 5 values, so several tasks have the same input.

`diff` is set by hand, not computed. Built by `scripts/make_tasks/build_easy_hard_tasks.py`. The level `medium` has since
been renamed `medium-hard` (`diff` 7): the same tasks, with the same ids, are in `easy_medium-easy_medium-hard_hard_40`.
