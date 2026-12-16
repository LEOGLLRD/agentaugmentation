"""Subset of the 108 airport tasks: N tasks per band of difficulty (newDiffMeasure).

Bands: [0, 3], (3, 6], (6, 9], (9, 12], (12, 15]. In each band, the share of isUnique tasks is kept (largest
remainder), and the tasks are spread over |G| (1, 3, 5) as evenly as the band allows. The draw is seeded, so the
same arguments give the same subset.

    .venv/bin/python scripts/make_tasks/subset_by_difficulty.py [--per-band 10] [--seed 0]

Writes tasks/airports/v5_ctx_resampled<total>/: tasks.csv, ground_truth.csv, manifest.json (copied from the 108)
and README.md. Rows are copied unchanged, so results on these tasks are the same as on the 108.
"""
import argparse
import hashlib
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "tasks/airports/v5_ctx_resampled108"
DIFF = ROOT / "data/new-diff-airports_ressampled.csv"
BANDS = [0, 3, 6, 9, 12, 15]

ap = argparse.ArgumentParser()
ap.add_argument("--per-band", type=int, default=10)
ap.add_argument("--seed", type=int, default=0)
args = ap.parse_args()

tasks = pd.read_csv(SRC / "tasks.csv", dtype={"paired_task_id": str})
diff = pd.read_csv(DIFF).rename(columns={"taskID": "task_id"})
t = tasks[["task_id", "size_G"]].merge(diff, on="task_id", how="left")
assert t.newDiffMeasure.notna().all() and len(t) == len(tasks)
t["band"] = pd.cut(t.newDiffMeasure, BANDS, include_lowest=True)
t["order"] = [hashlib.sha256(f"{args.seed}:{i}".encode()).hexdigest() for i in t.task_id]


def quotas(counts: pd.Series, n: int) -> dict:
    """n split over the groups in proportion to their counts (largest remainder)."""
    exact = counts / counts.sum() * n
    q = exact.astype(int)
    for k in (exact - q).sort_values(ascending=False).index[: n - q.sum()]:
        q[k] += 1
    return q.to_dict()


def spread(g: pd.DataFrame, n: int) -> list:
    """n tasks of g, taken in turn from each |G| (in seeded order)."""
    pools = [list(x.sort_values("order").task_id) for _, x in g.groupby("size_G")]
    out = []
    while len(out) < n:
        for p in pools:
            if p and len(out) < n:
                out.append(p.pop(0))
    return out


keep = []
for band, b in t.groupby("band", observed=True):
    assert len(b) >= args.per_band, f"band {band}: only {len(b)} tasks"
    for uniq, n in quotas(b.isUnique.value_counts(), args.per_band).items():
        keep += spread(b[b.isUnique == uniq], n)

out = ROOT / f"tasks/airports/v5_ctx_resampled{len(keep)}"
out.mkdir(exist_ok=True)
ids = set(keep)
tasks[tasks.task_id.isin(ids)].to_csv(out / "tasks.csv", index=False)
gt = pd.read_csv(SRC / "ground_truth.csv", dtype=str, keep_default_na=False)
gt[gt.task_id.isin(ids)].to_csv(out / "ground_truth.csv", index=False)
shutil.copy(SRC / "manifest.json", out / "manifest.json")
(out / "README.md").write_text(
    f"{len(keep)} of the 108 airport tasks of the paper (`tasks/airports/v5_ctx_resampled108`): {args.per_band} per band of\n"
    "`newDiffMeasure` (`data/new-diff-airports_ressampled.csv`), bands [0,3], (3,6], (6,9], (9,12], (12,15].\n"
    "In each band the isUnique share is kept and |G| is spread evenly. Same rows as the 108, so results on these\n"
    f"tasks are the same as on the full set. Built by `scripts/make_tasks/subset_by_difficulty.py --per-band {args.per_band} --seed {args.seed}`.\n"
)
s = t[t.task_id.isin(ids)]
print(f"{len(keep)} tasks -> {out.relative_to(ROOT)}")
print(pd.crosstab(s.band, [s.isUnique], margins=True))
print(pd.crosstab(s.band, s.size_G, margins=True))
