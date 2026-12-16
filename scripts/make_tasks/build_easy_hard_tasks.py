"""Build our own "easy" and "hard" airport tasks: find the name of the airport (H) from one given property (G).

- easy (diff = 0): G = the airport's IATA code.
- hard (diff = 10): G = the region (continent) of the airport's country, a context property. There are only
  5 regions, so several hard tasks have the same input, with different answers.

The diff values are set by hand, not computed. The same airports are used for both levels, so the two can be compared
airport by airport. They are drawn at random (seeded), with at most one airport per country.

    .venv/bin/python scripts/make_tasks/build_easy_hard_tasks.py [--per-level 10] [--seed 0]

Writes tasks/airports/easy_hard_<total>/: tasks.csv (same format as the other task sets, plus the columns `level` and
`diff`; the strata and the computed difficulty are left empty), ground_truth.csv and README.md.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from taskdef.sampling import make_task_id  # noqa: E402

GRAPH = ROOT / "tasks/airports/v2_ctx/intermediate"          # snapshot of the graph
EXAMPLES = ROOT / "data/examples/airports_v5.json"           # few-shot examples
PAPER_TASKS = ROOT / "tasks/airports/v5_ctx/tasks.csv"       # only used for its column names
COUNTRY_PATH = "Airport-[OF]->City-[IN]->Country"
LEVELS = {"easy": 0, "hard": 10}                             # level: diff

# --- Load the graph ---
nodes = pd.read_parquet(GRAPH / "snapshot/nodes.parquet")
edges = pd.read_parquet(GRAPH / "snapshot/edges.parquet", columns=["element_type", "src_id", "dst_id"])
centrality = pd.read_parquet(GRAPH / "centrality.parquet").set_index("element_id")
popularity = pd.read_parquet(GRAPH / "popularity.parquet").set_index(["element_type", "property_name"]).popularity

node_props = {node: json.loads(text) for node, text in zip(nodes.element_id, nodes.properties)}
node_type = dict(zip(nodes.element_id, nodes.element_type))


# --- Choose the airports ---
def neighbours(edge_type, source_type, target_type):
    """{source id: [target ids]} for one type of edge between two types of nodes."""
    selected = edges[(edges.element_type == edge_type)
                     & (edges.src_id.map(node_type) == source_type)
                     & (edges.dst_id.map(node_type) == target_type)]
    return selected.groupby("src_id").dst_id.agg(lambda ids: sorted(set(ids))).to_dict()


def find_usable_airports():
    """[(airport id, country id)] for every airport that can make a clear task."""
    cities_of = neighbours("OF", "Airport", "City")
    countries_of = neighbours("IN", "City", "Country")
    examples = {e["node_id"] for e in json.loads(EXAMPLES.read_text())["examples"]}

    airports = [node for node, type_ in node_type.items() if type_ == "Airport"]
    name_counts = pd.Series([node_props[a].get("name") for a in airports]).value_counts()
    iata_counts = pd.Series([node_props[a].get("iata") for a in airports]).value_counts()

    usable = []
    for airport in airports:
        # Not a few-shot example: its answer is shown in the few-shot prompts.
        if airport in examples:
            continue

        # A real airport (the graph also has other types), with a name and an IATA code.
        props = node_props[airport]
        name, iata = props.get("name"), props.get("iata")
        if props.get("type") != "airport" or not name or not iata:
            continue

        # Exactly one country, and its region is known.
        countries = {country for city in cities_of.get(airport, []) for country in countries_of.get(city, [])}
        if len(countries) != 1:
            continue
        country = countries.pop()
        if not node_props[country].get("region"):
            continue

        # The name and the code each belong to one airport only.
        if name_counts[name] > 1 or iata_counts[iata] > 1:
            continue

        # The code is not a word of the name: it would give a part of the answer.
        if iata.lower() in name.lower().split():
            continue

        usable.append((airport, country))
    return usable


def choose_airports(usable, count, seed):
    """Draw `count` airports at random, at most one per country."""
    # Sorting by a hash of (seed, id) shuffles the airports, always in the same order for the same seed.
    shuffled = sorted(usable, key=lambda pair: hashlib.sha256(f"{seed}:{pair[0]}".encode()).hexdigest())

    chosen, used_countries = [], set()
    for airport, country in shuffled:
        if country not in used_countries and len(chosen) < count:
            used_countries.add(country)
            chosen.append((airport, country))
    if len(chosen) < count:
        sys.exit(f"Only {len(chosen)} airports available (one per country), {count} asked.")
    return chosen


# --- Write the properties in the format of the other task sets ---
def scores(node, prop):
    """Popularity of the property, centrality of the node, and their product."""
    prop_popularity = float(popularity[node_type[node], prop])
    node_centrality = float(centrality.centrality[node])
    return {"popularity": prop_popularity, "centrality": node_centrality, "score": prop_popularity * node_centrality}


def property_to_find(airport):
    """H: the name of the airport. Its value is not given here, only in ground_truth.csv."""
    return {"prop_key": "Airport.name", "property_name": "name", "element_type": "Airport", "path": "Airport",
            "origin": "node", **scores(airport, "name")}


def given_property(node, prop, path, hops):
    """G: one known property. hops = distance from the airport (0 = its own property, more = context)."""
    return {"prop_key": f"{path}.{prop}", "property_name": prop, "element_type": node_type[node], "element_id": node,
            "path": path, "origin": "context" if hops else "node", "value": node_props[node][prop],
            **scores(node, prop), "hops": hops}


def build_task(airport, country, level, version):
    """One task: its row in tasks.csv and its row in ground_truth.csv."""
    h = property_to_find(airport)
    if level == "easy":
        g = given_property(airport, "iata", "Airport", hops=0)
    else:
        g = given_property(country, "region", COUNTRY_PATH, hops=2)
    is_own = g["origin"] == "node"

    # make_task_id expects objects (h.prop_key), not dicts.
    task_id = make_task_id("airports", airport, [SimpleNamespace(**h)], [SimpleNamespace(**g)])
    task = {
        "task_id": task_id,
        "task_set_version": version,
        "dataset": "airports",
        "node_type": "Airport",
        "node_id": airport,
        "node_centrality": centrality.centrality[airport],
        "node_centrality_raw": centrality.raw_centrality[airport],
        "size_H": 1,
        "size_G": 1,
        "H": json.dumps([h], ensure_ascii=False),
        "G": json.dumps([g], ensure_ascii=False),
        "n_G_own": int(is_own),
        "n_G_context": int(not is_own),
        "G_has_own_property": is_own,
        "G_max_hops": g["hops"],
        "G_context_fallback": False,
        "level": level,
        "diff": LEVELS[level],
    }
    answer = {
        "task_id": task_id,
        "prop_key": h["prop_key"],
        "value": json.dumps(node_props[airport]["name"], ensure_ascii=False),
        "value_type": "string",
    }
    return task, answer


def readme_text(per_level, seed):
    return f"""\
{per_level} easy and {per_level} hard, on the same {per_level} airports (one per country, drawn at random).
The property to find (H) is always the airport's `name`; one property is given (G):
- `level` = easy, `diff` = 0: the airport's IATA code;
- `level` = hard, `diff` = 10: the region (continent) of the airport's country. Only 5 values, so several
  hard tasks have the same input.

`diff` is set by hand, not computed. Built by `scripts/make_tasks/build_easy_hard_tasks.py --per-level {per_level} --seed {seed}`.
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-level", type=int, default=10, help="number of easy tasks (and of hard tasks)")
    parser.add_argument("--seed", type=int, default=0, help="another seed draws other airports")
    args = parser.parse_args()

    usable = find_usable_airports()
    chosen = choose_airports(usable, args.per_level, args.seed)

    # Every chosen airport gives one easy task and one hard task.
    total = args.per_level * len(LEVELS)
    version = f"airports-easy-hard-{total}"
    built = [build_task(airport, country, level, version) for level in LEVELS for airport, country in chosen]
    tasks, answers = zip(*built)

    # Same columns as the paper's tasks: the ones we don't fill (strata, difficulty...) stay empty.
    columns = list(pd.read_csv(PAPER_TASKS, nrows=0).columns) + ["level", "diff"]
    out = ROOT / f"tasks/airports/easy_hard_{total}"
    out.mkdir(exist_ok=True)
    pd.DataFrame(tasks).reindex(columns=columns).to_csv(out / "tasks.csv", index=False)
    pd.DataFrame(answers).to_csv(out / "ground_truth.csv", index=False)
    (out / "README.md").write_text(readme_text(args.per_level, args.seed))

    print(f"{len(usable)} airports possible; {total} tasks -> {out.relative_to(ROOT)}")
    for airport, country in chosen:
        props = node_props[airport]
        print(f"  {airport}  {props['iata']}  {node_props[country]['region']:<8}  {props['name']} ({props['country']})")


if __name__ == "__main__":
    main()
