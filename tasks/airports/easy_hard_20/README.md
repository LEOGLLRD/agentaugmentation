10 easy and 10 hard, on the same 10 airports (one per country, drawn at random).
The property to find (H) is always the airport's `name`; one property is given (G):
- `level` = easy, `diff` = 0: the airport's IATA code;
- `level` = hard, `diff` = 10: the region (continent) of the airport's country. Only 5 values, so several
  hard tasks have the same input.

`diff` is set by hand, not computed. Built by `scripts/make_tasks/build_easy_hard_tasks.py --per-level 10 --seed 0`.
