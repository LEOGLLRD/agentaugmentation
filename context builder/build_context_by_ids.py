"""
Compute context(n) for a set of Neo4j nodes, following the context definition of
``node_context.py`` (TASKDEFINITION_SPEC.md §4.3, §4.4):

1. the properties of ``n`` itself;
2. those of its direct neighbour nodes (both directions);
3. those of the edges between ``n`` and those neighbours;
4. those of the elements on outgoing many-to-one (n:1) paths from ``n``,
   expanded breadth-first with each node visited once (APOC ``NODE_GLOBAL``),
   up to ``--max-hops`` relationships (no limit by default).

Each element is kept once, with its shortest path from ``n``. A property is
identified by ``<path>.<property_name>``, e.g. ``Airport-[IN]->City.name`` or
``Airport<-[HAS]-Country.code``.

The n:1 relationships are detected with the rule of ``node_context.detect_n1``
(computed in Cypher, over the whole graph). Only the part of the graph that the
contexts need is then loaded into a ``node_context.Graph``, and
``node_context.context_elements`` is run on it unchanged.

The --node-ids file accepts numeric IDs from id(n), one per line. Lines starting
with # and blank lines are ignored. Without --node-ids, every node carrying one of
the config labels is processed.

Outputs, one set per node type (``":".join(labels(n))``):
* data/<type>_context[_selected_nodes].csv : one row per node, one column per
  prop_key; each cell is a JSON list of the values found on that path (one per
  context element, in context order).
* data/<type>_context_long[_selected_nodes].csv : one row per
  (node, context element, property).
* reports/<db>_n1_relationships.csv : the cardinality of each (A, R, B).
"""

import argparse
import dataclasses
import json
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set

import pandas as pd
from neo4j import GraphDatabase, basic_auth

from node_context import (
    ContextRef,
    Edge,
    Graph,
    N1Key,
    Node,
    cardinality,
    context_elements,
    hops,
    prop_key,
)
from orchestrate_neo4j import DbSpec, start_dbms, stop_current_dbms, stop_dbms, wait_for_bolt

BATCH_SIZE = 500


@dataclasses.dataclass
class DatabaseConfig:
    name: str
    home: str

    labels: Set[str]
    number_of_node: int
    number_of_edge: int
    avg_properties_node: float
    avg_properties_edge: float

    uri: str = "bolt://localhost:7687"
    username: str = "neo4j"
    password: str | None = None

    def get_db_spec(self) -> DbSpec:
        return DbSpec(self.name, self.home, self.uri, self.username, self.password)


def node_type(labels: Iterable[str]) -> str:
    return ":".join(labels)


def node_key(neo4j_id: int) -> str:
    return f"n{neo4j_id}"


def edge_key(neo4j_id: int) -> str:
    return f"e{neo4j_id}"


def neo4j_id(element_id: str) -> int:
    return int(element_id[1:])


def batched(values: List[Any], size: int = BATCH_SIZE) -> Iterable[List[Any]]:
    for start in range(0, len(values), size):
        yield values[start:start + size]


# ---------------------------------------------------------------------------
# Many-to-one detection (same rule as node_context.detect_n1, computed in Cypher)
# ---------------------------------------------------------------------------
Q_OUT_DEGREES = """
MATCH (s)-[r]->(t)
WITH s, labels(s) AS a, type(r) AS rel, labels(t) AS b, count(r) AS deg
RETURN a, rel, b, min(deg) AS minOut, max(deg) AS maxOut,
       count(s) AS sources, sum(deg) AS edges
"""

Q_IN_DEGREES = """
MATCH (s)-[r]->(t)
WITH t, labels(s) AS a, type(r) AS rel, labels(t) AS b, count(r) AS deg
RETURN a, rel, b, min(deg) AS minIn, max(deg) AS maxIn, count(t) AS targets
"""

Q_POPULATION = "MATCH (x) RETURN labels(x) AS labels, count(*) AS population"


def detect_n1_neo4j(session) -> Dict[N1Key, dict]:
    population: Counter = Counter()
    for rec in session.run(Q_POPULATION):
        population[node_type(rec["labels"])] += rec["population"]

    outs = {}
    for rec in session.run(Q_OUT_DEGREES):
        outs[(node_type(rec["a"]), rec["rel"], node_type(rec["b"]))] = rec
    ins = {}
    for rec in session.run(Q_IN_DEGREES):
        ins[(node_type(rec["a"]), rec["rel"], node_type(rec["b"]))] = rec

    stats: Dict[N1Key, dict] = {}
    for key, out in outs.items():
        a, _r, b = key
        inn = ins[key]
        # A node of type A (B) without R has out-degree (in-degree) 0.
        min_out = out["minOut"] if out["sources"] == population[a] else 0
        min_in = inn["minIn"] if inn["targets"] == population[b] else 0
        stats[key] = {
            "cardinality": cardinality(min_out, out["maxOut"], min_in, inn["maxIn"]),
            "max_out_degree": out["maxOut"],
            "max_in_degree": inn["maxIn"],
            "edges": out["edges"],
            "sources": out["sources"],
        }
    many_to_one = {r for (_a, r, _b), s in stats.items() if s["cardinality"] == "many-to-one"}
    for key, s in stats.items():
        s["n1"] = key[1] in many_to_one
    return dict(sorted(stats.items()))


# ---------------------------------------------------------------------------
# Loading the part of the graph the contexts need
# ---------------------------------------------------------------------------
Q_ROOTS = """
UNWIND $ids AS i
MATCH (n) WHERE id(n) = i
OPTIONAL MATCH (n)-[r]-()
WITH n, collect(DISTINCT r) AS rels
WITH n, [r IN rels | {r: r, o: CASE WHEN startNode(r) = n THEN endNode(r) ELSE startNode(r) END}] AS pairs
RETURN id(n) AS id, labels(n) AS labels, properties(n) AS props,
       [p IN pairs | {
           id: id(p.r), type: type(p.r), props: properties(p.r),
           src: id(startNode(p.r)), dst: id(endNode(p.r)),
           otherId: id(p.o), otherLabels: labels(p.o), otherProps: properties(p.o)
       }] AS rels
"""

Q_N1_OUT_EDGES = """
UNWIND $ids AS i
MATCH (a)-[r]->(b)
WHERE id(a) = i AND type(r) IN $types
RETURN id(r) AS id, type(r) AS type, properties(r) AS props,
       id(a) AS src, id(b) AS dst, labels(b) AS labels, properties(b) AS nodeProps
"""


def load_roots(session, graph: Graph, ids: List[int]) -> List[str]:
    """Load the root nodes with all their edges and neighbours; return the roots found."""
    found = []
    for batch in batched(ids):
        for rec in session.run(Q_ROOTS, ids=batch):
            root = node_key(rec["id"])
            graph.add_node(Node(root, node_type(rec["labels"]), rec["props"] or {}))
            found.append(root)
            for rel in rec["rels"]:
                other = node_key(rel["otherId"])
                graph.add_node(Node(other, node_type(rel["otherLabels"]), rel["otherProps"] or {}))
                graph.add_edge(Edge(
                    edge_key(rel["id"]), rel["type"],
                    node_key(rel["src"]), node_key(rel["dst"]), rel["props"] or {},
                ))
    return found


def load_n1_paths(session, graph: Graph, roots: List[str], n1_types: List[str], max_hops: Optional[int]) -> None:
    """Load the outgoing n:1 edges reachable from the roots, layer by layer.

    A node at distance d from a root is at distance <= d from the set of roots, so
    expanding the union of the roots breadth-first loads every edge a root's own
    breadth-first traversal can use.
    """
    if not n1_types:
        return
    n1 = set(n1_types)
    expanded: Set[str] = set(roots)  # their out-edges are already loaded
    frontier = {
        graph.edges[eid].dst
        for root in roots
        for eid in graph.out_edges.get(root, ())
        if graph.edges[eid].type in n1
    } - expanded
    depth = 1
    while frontier and (max_hops is None or depth < max_hops):
        reached: Set[str] = set()
        for batch in batched(sorted(neo4j_id(n) for n in frontier)):
            for rec in session.run(Q_N1_OUT_EDGES, ids=batch, types=n1_types):
                dst = node_key(rec["dst"])
                graph.add_node(Node(dst, node_type(rec["labels"]), rec["nodeProps"] or {}))
                graph.add_edge(Edge(
                    edge_key(rec["id"]), rec["type"],
                    node_key(rec["src"]), dst, rec["props"] or {},
                ))
                reached.add(dst)
        expanded |= frontier
        frontier = reached - expanded
        depth += 1


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------
def to_json(value: Any) -> str:
    return json.dumps(value, default=str, ensure_ascii=False)


def context_rows(graph: Graph, root: str, refs: List[ContextRef]):
    """Wide row (prop_key -> list of values) and long rows for one node."""
    root_id = neo4j_id(root)
    wide: Dict[str, Any] = {"node_id": root_id}
    long_rows = []
    for ref in refs:
        element = graph.nodes[ref.element_id] if ref.kind == "node" else graph.edges[ref.element_id]
        for name in sorted(element.props):
            value = element.props[name]
            key = prop_key(ref.path, name)
            wide.setdefault(key, []).append(value)
            long_rows.append({
                "node_id": root_id,
                "kind": ref.kind,
                "elementId": neo4j_id(ref.element_id),
                "path": ref.path,
                "hops": hops(ref.path),
                "property": name,
                "prop_key": key,
                "value": value if isinstance(value, (str, int, float, bool)) else to_json(value),
            })
    for key, values in wide.items():
        if key != "node_id":
            wide[key] = to_json(values)
    return wide, long_rows


def main(
    database_config: DatabaseConfig,
    node_ids: Optional[List[int]] = None,
    max_hops: Optional[int] = None,
    manage_dbms: bool = True,
) -> None:
    db_spec = database_config.get_db_spec()
    if manage_dbms:
        stop_current_dbms()
        start_dbms(db_spec)
        wait_for_bolt(db_spec.bolt_uri, db_spec.user, db_spec.password, db_spec.start_timeout)

    output_suffix = "_selected_nodes" if node_ids is not None else ""
    Path("data").mkdir(exist_ok=True)
    Path("reports").mkdir(exist_ok=True)

    driver = GraphDatabase.driver(
        database_config.uri, auth=basic_auth(database_config.username, database_config.password)
    )
    try:
        with driver.session() as session:
            print("Detecting many-to-one relationships")
            start = time.time()
            detected = detect_n1_neo4j(session)
            n1 = {key for key, info in detected.items() if info["n1"]}
            n1_types = sorted({rel for _a, rel, _b in n1})
            print(f"  n:1 relationship types: {n1_types} ({time.time() - start:.1f}s)")
            pd.DataFrame(
                [{"source": a, "relationship": r, "target": b, **info} for (a, r, b), info in detected.items()]
            ).to_csv(f"reports/{database_config.name}_n1_relationships.csv", index=False)

            if node_ids is None:
                node_ids = []
                for label in database_config.labels:
                    escaped = label.replace("`", "``")
                    node_ids += [rec["id"] for rec in session.run(f"MATCH (n:`{escaped}`) RETURN id(n) AS id")]
                node_ids = list(dict.fromkeys(node_ids))

            print(f"Loading the context subgraph of {len(node_ids)} node(s)")
            start = time.time()
            graph = Graph()
            roots = load_roots(session, graph, node_ids)
            missing = set(node_ids) - {neo4j_id(r) for r in roots}
            if missing:
                print(f"  {len(missing)} ID(s) not found in the database: {sorted(missing)[:20]}")
            load_n1_paths(session, graph, roots, n1_types, max_hops)
            graph.sort_adjacency(key=neo4j_id)
            print(f"  {len(graph.nodes)} nodes, {len(graph.edges)} edges loaded ({time.time() - start:.1f}s)")
    finally:
        driver.close()
        if manage_dbms:
            stop_dbms(db_spec)

    print("Computing contexts")
    wide_by_type: Dict[str, list] = defaultdict(list)
    long_by_type: Dict[str, list] = defaultdict(list)
    for root in sorted(set(roots), key=neo4j_id):
        refs = context_elements(graph, root, n1, max_hops)
        wide, long_rows = context_rows(graph, root, refs)
        root_type = graph.nodes[root].type
        wide_by_type[root_type].append(wide)
        long_by_type[root_type].extend(long_rows)

    for root_type, rows in wide_by_type.items():
        name = root_type.replace(":", "_")
        wide_path = f"data/{name}_context{output_suffix}.csv"
        long_path = f"data/{name}_context_long{output_suffix}.csv"
        pd.DataFrame(rows).to_csv(wide_path, index=False)
        pd.DataFrame(long_by_type[root_type]).to_csv(long_path, index=False)
        print(f"  {root_type}: {len(rows)} node(s) -> {wide_path}, {long_path}")


def read_node_ids(parser: argparse.ArgumentParser, path: str) -> List[int]:
    ids_path = Path(path)
    if not ids_path.is_file():
        parser.error(f"Fichier d'IDs introuvable : {ids_path}")
    ids = []
    with ids_path.open(encoding="utf-8") as ids_file:
        for line_number, line in enumerate(ids_file, start=1):
            value = line.strip()
            if not value or value.startswith("#"):
                continue
            try:
                ids.append(int(value))
            except ValueError:
                parser.error(
                    f"ID invalide à la ligne {line_number} de {ids_path}: {value!r}. "
                    "Ce script attend les IDs numériques retournés par id(n), pas elementId(n)."
                )
    ids = list(dict.fromkeys(ids))
    if not ids:
        parser.error(f"Aucun ID numérique trouvé dans {ids_path}")
    print(f"{len(ids)} ID(s) chargé(s) depuis {ids_path}")
    return ids


if __name__ == "__main__":
    parser = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument('config')
    parser.add_argument(
        '--node-ids',
        type=str,
        default=None,
        help="Fichier texte contenant les IDs numériques Neo4j (id(n)), un ID par ligne. "
             "Sans cette option, tous les noeuds des labels du config sont traités.",
    )
    parser.add_argument(
        '--max-hops',
        type=int,
        default=None,
        help="maximum number of relationships followed on the n:1 paths (no limit by default)",
    )
    parser.add_argument(
        '--no-dbms-management',
        action='store_true',
        help="use the already running Neo4j instance instead of stopping/starting the configured one",
    )
    args = parser.parse_args()

    with open(args.config) as f:
        database_config = json.load(f, object_hook=lambda x: DatabaseConfig(**x))

    main(
        database_config=database_config,
        node_ids=read_node_ids(parser, args.node_ids) if args.node_ids else None,
        max_hops=args.max_hops,
        manage_dbms=not args.no_dbms_management,
    )
