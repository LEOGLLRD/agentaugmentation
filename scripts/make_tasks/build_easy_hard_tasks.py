"""Build our own airport tasks by difficulty level: find hidden properties (H) from given ones (G).

Each level is a file in scripts/make_tasks/levels/ (easy.json, medium-easy.json, medium-hard.json, hard.json...): the
file name is the level's name. To add a level, add a file there, with
- diff: its difficulty, set by hand (not computed);
- hidden: the properties to find, each with its node (Airport, City or Country: the airport, its city or its country).
  The paper only hides properties of the airport itself;
- given: the known properties, in the same format;
- text: what is given, for the README of the task set.
The script doesn't have to change. Don't change a level that has runs: add a new one, with another name.

The airports are drawn at random (seeded), with at most one airport per country in each level. A level only uses the
airports where all its given and hidden properties are known. Levels with the same possible airports (easy and hard) get
the same draw, so they can be compared airport by airport.

    .venv/bin/python scripts/make_tasks/build_easy_hard_tasks.py [--levels easy hard] [--per-level 10] [--seed 0]
        [--levels-folder FOLDER] [--name NAME]

--levels-folder reads the levels from another folder (default: levels/), for test levels that must not be built with
the real ones. --name sets the name of the output folder and of the task set version.

Writes tasks/airports/<levels>_<total>/ (or <name>/) (easy_hard_20 with `--levels easy hard`; all the levels by default):
tasks.csv (same format as the other task sets, plus the columns `level` and `diff`; the strata and the computed
difficulty are left empty), ground_truth.csv and README.md.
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
from taskdef.graph import infer_type  # noqa: E402
from taskdef.sampling import SCALAR_TYPES, make_task_id  # noqa: E402

GRAPH = ROOT / "tasks/airports/v2_ctx/intermediate"          # snapshot of the graph
EXAMPLES = ROOT / "data/examples/airports_v5.json"           # few-shot examples
LEVELS_FOLDER = ROOT / "scripts/make_tasks/levels"           # one JSON file per difficulty level
PAPER_TASKS = ROOT / "tasks/airports/v5_ctx/tasks.csv"       # only used for its column names

# The nodes that can give a property: their path from the airport, and their distance to it (0 = the airport itself).
NODE_PATHS = {
    "Airport": ("Airport", 0),
    "City": ("Airport-[OF]->City", 1),
    "Country": ("Airport-[OF]->City-[IN]->Country", 2),
}


# --- Load the difficulty levels ---
def load_levels(folder):
    """{level name: {"diff", "hidden", "given", "text"}} of the JSON files of `folder`, from the easiest to the hardest."""
    levels = {}
    if not folder.is_dir():
        sys.exit(f"{folder}: no such folder")
    for path in folder.glob("*.json"):
        try:
            level = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            sys.exit(f"{path}: not valid JSON ({error})")

        missing = {"diff", "hidden", "given", "text"} - set(level)
        if missing:
            sys.exit(f"{path}: missing {', '.join(sorted(missing))}")
        for part in ("given", "hidden"):
            if not level[part]:
                sys.exit(f'{path}: "{part}" is empty')
            for item in level[part]:
                if item.get("node") not in NODE_PATHS or not item.get("property"):
                    sys.exit(f'{path}: {item} in "{part}" needs a "node" ({", ".join(NODE_PATHS)}) and a "property"')
        if any(item in level["given"] for item in level["hidden"]):
            sys.exit(f"{path}: the same property is both given and hidden")
        levels[path.stem] = level
    # The name decides between two levels with the same diff, so that the order is always the same.
    return dict(sorted(levels.items(), key=lambda item: (item[1]["diff"], item[0])))


# Read before the graph is loaded (slow), so that a mistake in a level file stops the script at once. The folder can
# be changed by --levels-folder, read here already as the other options need the level names.
_folder_option = argparse.ArgumentParser(add_help=False, allow_abbrev=False)  # --levels is not --levels-folder
_folder_option.add_argument("--levels-folder", type=Path, default=LEVELS_FOLDER)
LEVELS = load_levels(_folder_option.parse_known_args()[0].levels_folder)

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
    """Every airport that can make a clear task, as {"Airport": node id, "City": node id, "Country": node id}."""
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
        cities = cities_of.get(airport, [])
        countries = {country for city in cities for country in countries_of.get(city, [])}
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

        # With several cities we can't tell which one to use: no city (a level that needs it skips this airport).
        city = cities[0] if len(cities) == 1 else None
        usable.append({"Airport": airport, "City": city, "Country": country})
    return usable


def has_level_properties(place, level):
    """True if every given and hidden property of the level is known, and is a text or a number (not a list).

    0 is a real value: only a missing or empty one is refused.
    """
    for item in LEVELS[level]["given"] + LEVELS[level]["hidden"]:
        value = node_props.get(place[item["node"]], {}).get(item["property"])
        if value in (None, "") or infer_type(value) not in SCALAR_TYPES:
            return False
    return True


def choose_airports(usable, level, count, seed):
    """Draw `count` airports at random for a level, at most one per country."""
    possible = [place for place in usable if has_level_properties(place, level)]

    # Sorting by a hash of (seed, id) shuffles the airports, always in the same order for the same seed.
    possible.sort(key=lambda place: hashlib.sha256(f"{seed}:{place['Airport']}".encode()).hexdigest())

    chosen, used_countries = [], set()
    for place in possible:
        if place["Country"] not in used_countries and len(chosen) < count:
            used_countries.add(place["Country"])
            chosen.append(place)
    if len(chosen) < count:
        sys.exit(f"{level}: only {len(chosen)} airports available (one per country), {count} asked.")
    print(f"{level}: {len(possible)} airports possible")
    return chosen


# --- Write the properties in the format of the other task sets ---
def scores(node, prop):
    """Popularity of the property, centrality of the node, and their product."""
    prop_popularity = float(popularity[node_type[node], prop])
    node_centrality = float(centrality.centrality[node])
    return {"popularity": prop_popularity, "centrality": node_centrality, "score": prop_popularity * node_centrality}


def hidden_property(place, node_label, prop):
    """One property to find (H), of the airport, its city or its country. Its value is only in ground_truth.csv."""
    node = place[node_label]
    path, hops = NODE_PATHS[node_label]
    hidden = {"prop_key": f"{path}.{prop}", "property_name": prop, "element_type": node_label, "path": path,
              "origin": "context" if hops else "node", **scores(node, prop)}
    if hops:  # the paper's format has no element_id in H, because its H is always on the airport itself
        hidden["element_id"] = node
    return hidden


def given_property(place, node_label, prop):
    """One known property (G), of the airport, its city or its country."""
    node = place[node_label]
    path, hops = NODE_PATHS[node_label]
    return {"prop_key": f"{path}.{prop}", "property_name": prop, "element_type": node_label, "element_id": node,
            "path": path, "origin": "context" if hops else "node", "value": node_props[node][prop],
            **scores(node, prop), "hops": hops}


def build_task(place, level, version):
    """One task: its row in tasks.csv and its rows in ground_truth.csv (one per hidden property)."""
    airport = place["Airport"]
    hidden = [hidden_property(place, h["node"], h["property"]) for h in LEVELS[level]["hidden"]]
    given = [given_property(place, g["node"], g["property"]) for g in LEVELS[level]["given"]]
    own_count = sum(g["origin"] == "node" for g in given)

    # make_task_id expects objects (h.prop_key), not dicts.
    task_id = make_task_id("airports", airport, [SimpleNamespace(**h) for h in hidden],
                           [SimpleNamespace(**g) for g in given])
    task = {
        "task_id": task_id,
        "task_set_version": version,
        "dataset": "airports",
        "node_type": "Airport",
        "node_id": airport,
        "node_centrality": centrality.centrality[airport],
        "node_centrality_raw": centrality.raw_centrality[airport],
        "size_H": len(hidden),
        "size_G": len(given),
        "H": json.dumps(hidden, ensure_ascii=False),
        "G": json.dumps(given, ensure_ascii=False),
        "n_G_own": own_count,
        "n_G_context": len(given) - own_count,
        "G_has_own_property": own_count > 0,
        "G_max_hops": max(g["hops"] for g in given),
        "G_context_fallback": False,
        "level": level,
        "diff": LEVELS[level]["diff"],
    }
    answers = []
    for h in hidden:
        value = node_props[place[h["element_type"]]][h["property_name"]]
        answers.append({
            "task_id": task_id,
            "prop_key": h["prop_key"],
            "value": json.dumps(value, ensure_ascii=False),
            "value_type": infer_type(value),
        })
    return task, answers


def readme_text(levels, per_level, seed, options=""):
    counts = ", ".join(f"{per_level} {level}" for level in levels)
    details = []
    for level in levels:
        hidden = ", ".join(f"`{h['node']}.{h['property']}`" for h in LEVELS[level]["hidden"])
        diff, text = LEVELS[level]["diff"], LEVELS[level]["text"]
        details.append(f"- `level` = {level}, `diff` = {diff}. H: {hidden}. G: {text}")
    details = "\n".join(details)
    return f"""\
{counts} tasks. The airports are drawn at random, one per country in each level.
Levels with the same possible airports use the same ones.
H = the properties to find, G = the given properties:
{details}

`diff` is set by hand, not computed. Built by
`scripts/make_tasks/build_easy_hard_tasks.py --levels {" ".join(levels)} --per-level {per_level} --seed {seed}{options}`.
"""


def main():
    parser = argparse.ArgumentParser(parents=[_folder_option])
    parser.add_argument("--levels", nargs="+", choices=list(LEVELS), default=list(LEVELS), help="default: all")
    parser.add_argument("--per-level", type=int, default=10, help="number of tasks of each level")
    parser.add_argument("--seed", type=int, default=0, help="another seed draws other airports")
    parser.add_argument("--name", help="name of the output folder and of the task set (default: <levels>_<total>)")
    args = parser.parse_args()
    # From the easiest to the hardest, whatever the order they are given in.
    levels = [level for level in LEVELS if level in args.levels]

    total = args.per_level * len(levels)
    name = args.name or f"{'_'.join(levels)}_{total}"
    version = f"airports-{name.replace('_', '-')}" if args.name else f"airports-{'-'.join(levels)}-{total}"
    usable = find_usable_airports()
    tasks, answers = [], []
    for level in levels:
        for place in choose_airports(usable, level, args.per_level, args.seed):
            task, task_answers = build_task(place, level, version)
            tasks.append(task)
            answers.extend(task_answers)

            values = ", ".join(str(g["value"]) for g in json.loads(task["G"]))
            props = node_props[place["Airport"]]
            print(f"  {place['Airport']}  {values:<16}  {props['name']} ({props['country']})")

    # Same columns as the paper's tasks: the ones we don't fill (strata, difficulty...) stay empty.
    columns = list(pd.read_csv(PAPER_TASKS, nrows=0).columns) + ["level", "diff"]
    out = ROOT / f"tasks/airports/{name}"
    out.mkdir(exist_ok=True)
    pd.DataFrame(tasks).reindex(columns=columns).to_csv(out / "tasks.csv", index=False)
    pd.DataFrame(answers).to_csv(out / "ground_truth.csv", index=False)
    options = ""
    if args.levels_folder.resolve() != LEVELS_FOLDER.resolve():
        options += f" --levels-folder {args.levels_folder.resolve().relative_to(ROOT)}"
    if args.name:
        options += f" --name {args.name}"
    (out / "README.md").write_text(readme_text(levels, args.per_level, args.seed, options))
    print(f"{total} tasks -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
