"""Strategy A, offline (LLM_SPEC.md §10): rendering, parsing, runner, resume, repair, batch, leakage."""

import builtins
import csv
import json
from pathlib import Path

import pytest
import yaml

from llmcore.config import ConfigError, ModelConfig
from llmcore.providers.mock import MockProvider
from strategy_a import batch
from strategy_a.config import load_config
from strategy_a.parsing import parse_response
from strategy_a.results import read_results
from strategy_a.runner import Runner
from strategy_a.tasks import Task
from strategy_a.templates import load_template, path_label, render, target_labels

ROOT = Path(__file__).resolve().parents[1]

H = [
    {"prop_key": "Airport.elevation", "property_name": "elevation", "element_type": "Airport", "path": "Airport"},
    {"prop_key": "Airport.runways", "property_name": "runways", "element_type": "Airport", "path": "Airport"},
]
G = [
    {"prop_key": "Airport.name", "property_name": "name", "element_type": "Airport", "element_id": "SBGR",
     "path": "Airport", "value": "Guarulhos International"},
    {"prop_key": "Airport-[IN]->City.name", "property_name": "name", "element_type": "City", "element_id": "c1",
     "path": "Airport-[IN]->City", "value": "São Paulo"},
]


def write_tasks(path: Path, n: int = 2) -> None:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["task_id", "task_set_version", "node_type", "node_id", "H", "G", "difficulty"])
        w.writeheader()
        for i in range(n):
            g = [dict(G[0], value=f"Airport {i}", element_id=f"N{i}"), G[1]]  # distinct prompts per task
            w.writerow({"task_id": f"t{i}", "task_set_version": "toy-v1", "node_type": "Airport", "node_id": f"N{i}",
                        "H": json.dumps(H), "G": json.dumps(g), "difficulty": "1.0"})


@pytest.fixture
def setup(tmp_path):
    write_tasks(tmp_path / "tasks.csv")
    (tmp_path / "ground_truth.csv").write_text("task_id,prop_key,value,value_type\n")

    def make(templates=None, models=None, **extra):
        cfg = {
            "inputs": {"tasks": str(tmp_path / "tasks.csv")},
            "runs_per_task": 3,
            "pfe_tokenizer": "simple",
            "output_dir": str(tmp_path / "out"),
            "templates": templates
            or [
                {"id": "base_zero_shot", "file": str(ROOT / "templates/base_zero_shot.v1.txt")},
                {"id": "compact_cot", "file": str(ROOT / "templates/compact_cot.v1.txt")},
            ],
            "models": models or [{"id": "m1", "provider": "mock", "params": {"temperature": 0.7, "max_tokens": 64}}],
            **extra,
        }
        path = tmp_path / "cfg.yaml"
        path.write_text(yaml.safe_dump(cfg))
        return load_config(path)

    return make


# Templates ------------------------------------------------------------------


def test_labels():
    assert path_label("Airport", "name") == "Airport name"
    assert path_label("Airport-[IN]->City", "name") == "City (the Airport is IN this City) name"
    assert path_label("Airport<-[HAS]-Country", "name") == "Country (this Country HAS the Airport) name"
    assert path_label("Airport-[HAS_ROUTE]->", "distance") == "HAS_ROUTE relationship of the Airport: distance"
    dup = [dict(H[0]), dict(H[0], prop_key="Airport-[IN]->City.elevation", path="Airport-[IN]->City", element_type="City")]
    labels = target_labels(dup)
    assert len(labels) == 2 and set(labels.values()) == {"Airport.elevation", "Airport-[IN]->City.elevation"}


def test_render_all_templates():
    task = Task("t", "v", "Airport", "SBGR", H, G)
    for f in sorted((ROOT / "templates").glob("*.txt")):
        tpl = load_template(f)
        r = render(tpl, task, "", "list")
        assert "- City (the Airport is IN this City) name: São Paulo" in r.user
        assert '"elevation": "<value or null>"' in r.user
        assert "{" + "known_properties}" not in r.user
        assert r.labels == {"elevation": "Airport.elevation", "runways": "Airport.runways"}


def test_template_placeholder_errors(tmp_path):
    bad = tmp_path / "bad.v1.txt"
    bad.write_text("### USER\n{known_properties} {target_properties} {output_format} {oops}")
    with pytest.raises(ConfigError, match="unknown placeholders"):
        load_template(bad)
    bad.write_text("### USER\n{known_properties} {target_properties}")
    with pytest.raises(ConfigError, match="missing required"):
        load_template(bad)
    ok = tmp_path / "ok.v1.txt"
    ok.write_text("### USER\n{known_properties} {target_properties} {output_format} literal {{braces}}")
    assert "literal {braces}" in render(load_template(ok), Task("t", "v", "Airport", "n", H, G), "", "list").user


# Parsing ---------------------------------------------------------------------

LABELS = {"elevation": "Airport.elevation", "runways": "Airport.runways"}


@pytest.mark.parametrize(
    "text, expected, ok",
    [
        ('{"elevation": "2459 ft", "runways": 2}', {"Airport.elevation": "2459 ft", "Airport.runways": 2}, True),
        ('Sure! Here it is: {"elevation": 750, "runways": null} Hope it helps.', {"Airport.elevation": 750, "Airport.runways": None}, True),
        ('Reasoning {"draft": 1}...\n```json\n{"elevation": 750, "runways": 3,}\n```', {"Airport.elevation": 750, "Airport.runways": 3}, True),
        ("{'elevation': 'x', 'runways': None}", {"Airport.elevation": "x", "Airport.runways": None}, True),
        ('{"Elevation": 1, "extra": 5}', {"Airport.elevation": 1, "Airport.runways": None}, True),
        ("I don't know.", {"Airport.elevation": None, "Airport.runways": None}, False),
        ('{"answer": 5}', {"Airport.elevation": None, "Airport.runways": None}, False),
    ],
)
def test_parse(text, expected, ok):
    r = parse_response(text, LABELS, H)
    assert r.predictions == expected
    assert r.ok is ok


def test_parse_events():
    r = parse_response('{"Elevation": 1, "extra": 5}', LABELS, H)
    assert "extra_key:extra" in r.events and "missing_key:Airport.runways" in r.events


# Runner ----------------------------------------------------------------------


def no_ground_truth(monkeypatch):
    real_open = builtins.open

    def guarded(file, *args, **kwargs):
        if Path(str(file)).name == "ground_truth.csv":
            raise AssertionError("Strategy A opened ground_truth.csv")
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded)


def test_run_end_to_end_and_resume(setup, monkeypatch):
    no_ground_truth(monkeypatch)
    cfg = setup()
    counts = Runner(cfg, log=lambda m: None).run()
    assert counts == {"ok": 2 * 2 * 3}  # tasks × variants × runs
    out = Path(cfg.output_dir)
    rows = read_results(out / "results.csv")
    keys = {(r["task_id"], r["variant"], r["run_index"]) for r in rows}
    assert len(rows) == len(keys) == 12
    r = rows[0]
    assert r["strategy"] == "A" and r["evidence"] == "{}" and r["search_calls"] == "0"
    assert set(json.loads(r["predictions"])) == {"Airport.elevation", "Airport.runways"}
    assert int(r["pfe_tokens"]) > 0 and r["prompt_version"] == "v1"
    logs = [json.loads(line) for line in (out / "runs.jsonl").read_text().splitlines()]
    assert len(logs) == 12 and logs[0]["label_map"] == LABELS
    manifest = json.loads((out / "run_manifest.json").read_text())
    assert manifest["status_counts"] == {"ok": 12}

    # Resume: nothing new, no duplicates.
    assert Runner(cfg, log=lambda m: None).run() == {}
    assert len(read_results(out / "results.csv")) == 12


def test_runs_are_cached_separately(setup):
    cfg = setup(templates=[{"id": "base_zero_shot", "file": str(ROOT / "templates/base_zero_shot.v1.txt")}])
    mock = MockProvider(cfg.models[0])
    Runner(cfg, providers={"m1": mock}, log=lambda m: None).run()
    assert len(mock.calls) == 2 * 3
    assert sorted({c.run_index for c in mock.calls}) == [1, 2, 3]


def test_repair_call(setup):
    cfg = setup(templates=[{"id": "base_zero_shot", "file": str(ROOT / "templates/base_zero_shot.v1.txt")}])
    def answer(req):  # first call: no JSON; repair call (3 messages): valid JSON
        return '{"elevation": 10, "runways": 1}' if len(req.messages) == 3 else "no json here"

    mock = MockProvider(cfg.models[0], responder=answer)
    counts = Runner(cfg, providers={"m1": mock}, log=lambda m: None).run()
    assert counts == {"ok": 6}
    logs = [json.loads(line) for line in (Path(cfg.output_dir) / "runs.jsonl").read_text().splitlines()]
    assert all(log["repaired"] and len(log["calls"]) == 2 for log in logs)
    assert json.loads(read_results(Path(cfg.output_dir) / "results.csv")[0]["predictions"])["Airport.elevation"] == 10


def test_parse_error_and_truncated(setup):
    cfg = setup(templates=[{"id": "base_zero_shot", "file": str(ROOT / "templates/base_zero_shot.v1.txt")}], repair=False)
    texts = iter([("nothing", "stop"), ('{"elevation": 1', "length"), ('{"elevation": 1}', "length")] * 10)
    mock = MockProvider(cfg.models[0], responder=lambda req: next(texts))
    counts = Runner(cfg, providers={"m1": mock}, log=lambda m: None).run()
    assert counts["parse_error"] >= 1 and counts["truncated"] >= 1


def test_temperature_zero_rejected():
    with pytest.raises(ConfigError, match="temperature"):
        ModelConfig.from_dict({"id": "x", "provider": "mock", "params": {"temperature": 0}})


def test_model_defaults_merge():
    defaults = {"provider": "ollama", "params": {"temperature": 0.7, "max_tokens": 100}, "options": {"num_ctx": 8192, "seed": 0}}
    m = ModelConfig.from_dict({"id": "q", "model": "qwen3:14b", "options": {"think": False}, "params": {"max_tokens": 50}}, defaults)
    assert m.options == {"num_ctx": 8192, "seed": 0, "think": False}
    assert m.params == {"temperature": 0.7, "max_tokens": 50}
    assert m.max_concurrency == 1  # Ollama default


def test_few_shot_leakage(setup, tmp_path):
    ex = {"version": "v1", "examples": [{"node_id": "N0", "node_type": "Airport", "G": G, "H": H[:1], "answers": {"Airport.elevation": 1}}]}
    (tmp_path / "ex.json").write_text(json.dumps(ex))
    cfg = setup(
        templates=[{"id": "base_few_shot", "file": str(ROOT / "templates/base_few_shot.v1.txt"), "n_examples": [1]}],
        inputs={"tasks": str(tmp_path / "tasks.csv"), "examples": str(tmp_path / "ex.json")},
    )
    with pytest.raises(ConfigError, match="appear in tasks.csv"):
        Runner(cfg, log=lambda m: None).prepare()


def test_few_shot_variants(setup, tmp_path):
    ex = {"version": "v1", "examples": [
        {"node_id": f"X{i}", "node_type": "Airport", "G": G, "H": H[:1], "answers": {"Airport.elevation": i}} for i in range(3)
    ]}
    (tmp_path / "ex.json").write_text(json.dumps(ex))
    cfg = setup(
        templates=[{"id": "base_few_shot", "file": str(ROOT / "templates/base_few_shot.v1.txt"), "n_examples": [1, 3]}],
        inputs={"tasks": str(tmp_path / "tasks.csv"), "examples": str(tmp_path / "ex.json")},
    )
    runner = Runner(cfg, log=lambda m: None)
    runner.prepare()
    assert [v.id for v in runner.variants] == ["base_few_shot_1", "base_few_shot_3"]
    assert runner.pfe[("base_few_shot_3", "m1")] > runner.pfe[("base_few_shot_1", "m1")]
    user = runner.jobs()[0].rendered.user
    assert "Example 1" in user and '{"elevation": 0}' in user


def test_batch_flow(setup):
    cfg = setup()
    runner = Runner(cfg, log=lambda m: None)
    submitted = batch.submit(runner)
    assert sum(b["n"] for b in submitted) == 12
    assert batch.collect(Runner(cfg, log=lambda m: None))["ok"] == 12
    counts = Runner(cfg, log=lambda m: None).run(cache_only=True)
    assert counts == {"ok": 12}
    rows = read_results(Path(cfg.output_dir) / "results.csv")
    assert all(r["latency_s"] == "" for r in rows)  # batch: queue time is not model time


def test_cache_only_skips_missing(setup):
    cfg = setup()
    counts = Runner(cfg, log=lambda m: None).run(cache_only=True)
    assert counts == {"not_cached": 12}
    assert read_results(Path(cfg.output_dir) / "results.csv") == []


def test_given_own_keeps_only_the_nodes_properties():
    from strategy_a.tasks import Task
    from strategy_a.templates import given

    G = [{"path": "Airport", "property_name": "name", "value": "Orly", "origin": "node"},
         {"path": "Airport-[IN]->City", "property_name": "name", "value": "Paris", "origin": "context"},
         {"path": "Airport", "property_name": "icao", "value": "LFPO"}]  # no origin column: own by path
    task = Task("t", "v", "Airport", "LFPO", [{"prop_key": "Airport.iata", "property_name": "iata"}], G)
    assert given(task, "all") is task
    assert [g["property_name"] for g in given(task, "own").G] == ["name", "icao"]
    assert len(task.G) == 3  # the task itself is not changed


def test_figure2_prompts_render_the_published_input_notes_and_examples():
    from strategy_a.tasks import Example
    from strategy_a.templates import render_examples

    G = [{"path": "Airport", "property_name": "dst", "element_type": "Airport", "value": "E", "origin": "node"},
         {"path": "Airport-[ROUTE_TO]->Airport", "property_name": "city", "element_type": "Airport", "value": "Nome",
          "origin": "context"},
         {"path": "Airport-[ROUTE_TO]->", "property_name": "equipment", "element_type": "ROUTE_TO", "value": "CNT",
          "origin": "context"}]
    H = [{"prop_key": "Airport.timezone", "property_name": "timezone", "element_type": "Airport", "path": "Airport"}]
    task = Task("t", "v", "Airport", "X", H, G)
    notes = {"timezone": "hours offset from UTC", "dst": "OpenFlights DST code", "distCity": "unused"}
    for name in ("zero", "zerocot", "compact"):
        r = render(load_template(ROOT / f"templates/figure2/{name}.v2.txt"), task, "", "list", notes=notes)
        assert "input: dst:E" in r.user
        assert "[['node', ['ROUTE_TO'], 'Airport', 'city', 'Nome'], ['edge', ['ROUTE_TO'], 'ROUTE_TO', 'equipment', 'CNT']]" in r.user
        assert "- timezone: hours offset from UTC" in r.system and "- dst: OpenFlights DST code" in r.system
        assert "distCity" not in r.system and "timezone" in r.system
    own_only = Task("t", "v", "Airport", "X", H, G[:1])
    r = render(load_template(ROOT / "templates/figure2/zero.v2.txt"), own_only, "", "list")
    assert "context: [NO_CONTEXT_ADDED]." in r.user and "Notes on some properties" not in r.system
    tpl = load_template(ROOT / "templates/figure2/few.v2.txt")
    ex = Example("KXYZ", "Airport", [{"prop_key": "Airport.altitude", "property_name": "altitude", "path": "Airport"}],
                 [{"path": "Airport", "property_name": "iata", "value": "XYZ"}], {"Airport.altitude": 672.0})
    text = render_examples(tpl, [ex], "list")
    assert text == '## Input\n\niata: "XYZ"\n\n## Output\n\nproperty,value\naltitude, 672'
    r = render(tpl, task, text, "list")
    assert "# Examples\n\n## Input" in r.system and r.user.startswith("Here is the entity")


# How G is written, defined in the template (PAPER_INPUT, OWN/CONTEXT/KNOWN_PROPERTY sections) -------------------

_FMT_H = [{"prop_key": "Airport.altitude", "property_name": "altitude"}]
_FMT_G = [
    {"property_name": "name", "element_type": "Airport", "path": "Airport", "origin": "node", "value": "Lyon"},
    {"property_name": "iata", "element_type": "Airport", "path": "Airport", "origin": "node", "value": "LYS"},
    {"property_name": "cpi", "element_type": "Country", "path": "Airport-[OF]->City-[IN]->Country",
     "origin": "context", "value": 110.62},
    {"property_name": "airline", "element_type": "ROUTE_TO", "path": "Airport<-[ROUTE_TO]-",
     "origin": "context", "value": "AA"},
]


def _fmt_template(tmp_path, body: str):
    p = tmp_path / "fmt.v1.txt"
    p.write_text(body, encoding="utf-8")
    return load_template(p)


def test_paper_input_section(tmp_path):
    tpl = _fmt_template(tmp_path, """### SYSTEM
Find {properties_csv}.
### USER
{paper_input}
### PAPER_INPUT
Entity ({node_type}):
{own_properties}
Context:
{context_properties}
### OWN_PROPERTY
* {property} = {value}
### CONTEXT_PROPERTY
* {element}.{property} = {value} via {relationships} ({kind})
""")
    user = render(tpl, Task("t", "v", "Airport", "X", _FMT_H, _FMT_G), "", "list").user
    assert user == ("Entity (Airport):\n* name = Lyon\n* iata = LYS\nContext:\n"
                    "* Country.cpi = 110.62 via OF, IN (node)\n* ROUTE_TO.airline = AA via ROUTE_TO (edge)")
    no_ctx = render(tpl, Task("t", "v", "Airport", "X", _FMT_H, _FMT_G[:2]), "", "list").user
    assert no_ctx.endswith("Context:\nnone")


def test_paper_input_section_can_rebuild_the_published_input(tmp_path):
    from strategy_a.templates import paper_input

    tpl = _fmt_template(tmp_path, """### SYSTEM
Find {properties_csv}.
### USER
{paper_input}
### PAPER_INPUT
Here is the entity extracted from the database that you should seek information about:

input: {own_properties}

Here are some relationships and relationships information about this property in the graph: [{context_properties}].
### OWN_PROPERTY
{property}:{value}
### OWN_SEPARATOR
,
### CONTEXT_PROPERTY
{entry}
### CONTEXT_SEPARATOR
, 
""")
    task = Task("t", "v", "Airport", "X", _FMT_H, _FMT_G)
    published = paper_input(task).replace("Information coming from the entity itself: ", "input: ")
    assert render(tpl, task, "", "list").user == published


def test_known_property_section(tmp_path):
    tpl = _fmt_template(tmp_path, """### USER
Known:
{known_properties}
Find {properties_csv}.
### KNOWN_PROPERTY
{label} | {value}
### KNOWN_SEPARATOR
\\n
""")
    user = render(tpl, Task("t", "v", "Airport", "X", _FMT_H, _FMT_G[:3]), "", "list").user
    assert user == ("Known:\nAirport name | Lyon\nAirport iata | LYS\n"
                    "Country (path: Airport-[OF]->City-[IN]->Country) cpi | 110.62\nFind altitude.")


def test_format_section_errors(tmp_path):
    with pytest.raises(ConfigError, match="unknown placeholders in OWN_PROPERTY"):
        _fmt_template(tmp_path, "### USER\n{paper_input} {properties_csv}\n### PAPER_INPUT\n{own_properties}\n"
                                "### OWN_PROPERTY\n{nope}\n")
    with pytest.raises(ConfigError, match="only apply inside a PAPER_INPUT"):
        _fmt_template(tmp_path, "### USER\n{paper_input} {properties_csv}\n### OWN_PROPERTY\n{property}\n")
    with pytest.raises(ConfigError, match="no {paper_input}"):
        _fmt_template(tmp_path, "### USER\n{known_properties} {properties_csv}\n### PAPER_INPUT\n{own_properties}\n")


def test_cypher_and_triples_placeholders():
    from strategy_a.templates import cypher_pattern, property_fields, triples

    own, ctx, edge = _FMT_G[0], _FMT_G[2], _FMT_G[3]
    back = {"property_name": "flights", "element_type": "Airport", "path": "Airport<-[ROUTE_TO]-Airport",
            "origin": "context", "value": 5850}
    assert property_fields(own, "Airport")["value_literal"] == '"Lyon"'
    assert property_fields(ctx, "Airport")["value_literal"] == "110.62"
    assert cypher_pattern(own) == '(n:Airport {name: "Lyon"})'
    assert cypher_pattern(ctx) == "(n:Airport)-[:OF]->(:City)-[:IN]->(:Country {cpi: 110.62})"
    assert cypher_pattern(edge) == '(n:Airport)<-[:ROUTE_TO {airline: "AA"}]-()'
    assert cypher_pattern(back) == "(n:Airport)<-[:ROUTE_TO]-(:Airport {flights: 5850})"
    assert triples(own) == "(this Airport, name, Lyon)"
    assert triples(ctx) == "(this Airport, OF, a City), (that City, IN, a Country), (that Country, cpi, 110.62)"
    assert triples(edge) == "(a node, ROUTE_TO, this Airport), (that ROUTE_TO, airline, AA)"
    assert triples(back) == "(an Airport, ROUTE_TO, this Airport), (that Airport, flights, 5850)"


def test_cypher_template(tmp_path):
    tpl = _fmt_template(tmp_path, """### SYSTEM
Find {properties_csv}.
### USER
{paper_input}
### PAPER_INPUT
(n:{node_type} {{{own_properties}}})
{context_properties}
### OWN_PROPERTY
{property}: {value_literal}
### OWN_SEPARATOR
, 
### NO_OWN

### CONTEXT_PROPERTY
{cypher}
""")
    user = render(tpl, Task("t", "v", "Airport", "X", _FMT_H, _FMT_G), "", "list").user
    assert user.splitlines() == ['(n:Airport {name: "Lyon", iata: "LYS"})',
                                 "(n:Airport)-[:OF]->(:City)-[:IN]->(:Country {cpi: 110.62})",
                                 '(n:Airport)<-[:ROUTE_TO {airline: "AA"}]-()']
    assert render(tpl, Task("t", "v", "Airport", "X", _FMT_H, _FMT_G[2:3]), "", "list").user.startswith(
        "(n:Airport {})")



def test_property_notes_keyed_by_node_pick_the_property_s_own_node():
    """A notes file can key a definition by node (Airport.name) or by name only (name): the node key wins."""
    from strategy_a.templates import render_property_notes

    H = [{"prop_key": "Airport.name", "property_name": "name", "element_type": "Airport"}]
    G = [{"prop_key": "Airport-[OF]->City.name", "property_name": "name", "element_type": "City", "value": "lyon"},
         {"prop_key": "Airport.iata", "property_name": "iata", "element_type": "Airport", "value": "LYS"},
         {"prop_key": "Airport.icao", "property_name": "icao", "element_type": "Airport", "value": "LFLL"}]
    task = Task("t", "v", "Airport", "LFLL", H, G)

    by_node = {"Airport.name": "name of the airport", "City.name": "name of the city", "iata": "IATA code"}
    assert render_property_notes(task, by_node) == (
        "Notes on some properties:\n- name: name of the airport\n- name: name of the city\n- iata: IATA code")

    # By name only (airports.v2.yaml): one line per name, as before the node keys existed.
    assert render_property_notes(task, {"name": "a name", "icao": "ICAO code"}) == (
        "Notes on some properties:\n- name: a name\n- icao: ICAO code")


def test_target_provenance_names_the_node_of_each_property_to_find():
    """{target_provenance}: one line per property of H, with its node and the path from the node of the task."""
    from strategy_a.templates import render_target_provenance

    H = [{"prop_key": "Airport.iata", "property_name": "iata", "element_type": "Airport", "path": "Airport"},
         {"prop_key": "Airport-[OF]->City-[IN]->Country.armed_forces", "property_name": "armed_forces",
          "element_type": "Country", "path": "Airport-[OF]->City-[IN]->Country"},
         {"prop_key": "Airport<-[ROUTE_TO]-.airline", "property_name": "airline", "element_type": "ROUTE_TO",
          "path": "Airport<-[ROUTE_TO]-"}]
    task = Task("t", "v", "Airport", "LFLL", H, [])
    assert render_target_provenance(task) == (
        "- iata: a property of the Airport itself\n"
        "- armed_forces: a property of a Country linked to the Airport (path: Airport-[OF]->City-[IN]->Country)\n"
        "- airline: a property of a ROUTE_TO relationship of the Airport (path: Airport<-[ROUTE_TO]-)")
