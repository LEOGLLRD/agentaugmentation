"""Prompt templates: parsing, rendering and PFE (LLM_SPEC.md §5).

Template file::

    ### SYSTEM
    <system instructions>
    ### USER
    <user message with {placeholders}>
    ### EXAMPLE
    <optional: how one few-shot example is written>

A file without markers is a user message only. ``{{`` and ``}}`` are literal braces.

Optional sections that change how the given properties G are written. Without them, ``{paper_input}`` and
``{known_properties}`` are written exactly as in the paper (``paper_input()``, ``render_known()``)::

    ### PAPER_INPUT
    <the whole {paper_input}, with {own_properties}, {context_properties} and {node_type}>
    ### OWN_PROPERTY
    <one property of the node itself, in {paper_input}>            default: - {property}: {value}
    ### CONTEXT_PROPERTY
    <one property of the context, in {paper_input}>                default: - {label}: {value}
    ### KNOWN_PROPERTY
    <one property of G (own or context), in {known_properties}>    default: the built-in list / JSON
    ### OWN_SEPARATOR, ### CONTEXT_SEPARATOR, ### KNOWN_SEPARATOR
    <text between two properties; \n is a line break>              default: \n
    ### NO_OWN, ### NO_CONTEXT
    <{own_properties} / {context_properties} when there is none; {node_type} allowed>  default: none

One property is written with {property}, {value}, {element} (its node or relationship type), {path}
(``Airport-[OF]->City-[IN]->Country``), {label} (``Country (path: ...) cpi``), {relationships} (``OF, IN``),
{kind} (``node`` or ``edge``), {entry} (the published ``['node', ['OF', 'IN'], 'Country', 'cpi', 110.62]``),
{node_type}, and:

- {value_literal}: the value as a Cypher / JSON literal, text quoted (``"Italy"``, ``110.62``);
- {cypher}: the property as a Cypher pattern, ``(n:Airport {iata: "LYS"})``,
  ``(n:Airport)-[:OF]->(:City)-[:IN]->(:Country {cpi: 110.62})``, ``(n:Airport)<-[:ROUTE_TO {airline: "AA"}]-()``;
- {triples}: the property as (subject, predicate, object) triples, one per hop, ``(this Airport, iata, LYS)``,
  ``(this Airport, OF, a City), (that City, IN, a Country), (that Country, cpi, 110.62)``,
  ``(a node, ROUTE_TO, this Airport), (that ROUTE_TO, airline, AA)``.

The few-shot examples use KNOWN_PROPERTY too.

``{target_provenance}`` (SYSTEM or USER) writes where each property of H comes from, one line each:
``- armed_forces: a property of a Country linked to the Airport (path: Airport-[OF]->City-[IN]->Country)``.
"""

from __future__ import annotations

import dataclasses

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from llmcore.config import ConfigError

from .tasks import Example, Task

PLACEHOLDER = re.compile(r"\{\{|\}\}|\{([A-Za-z_][A-Za-z0-9_]*)\}")
# How G is written (optional): the {paper_input} block, one property, the text between properties, the empty case.
FORMAT_SECTIONS = ("PAPER_INPUT", "OWN_PROPERTY", "CONTEXT_PROPERTY", "KNOWN_PROPERTY",
                   "OWN_SEPARATOR", "CONTEXT_SEPARATOR", "KNOWN_SEPARATOR", "NO_OWN", "NO_CONTEXT")
SECTIONS = ("SYSTEM", "USER", "EXAMPLE") + FORMAT_SECTIONS
PAPER_INPUT_ALLOWED = {"own_properties", "context_properties", "node_type"}
PROPERTY_ALLOWED = {"property", "value", "element", "path", "label", "relationships", "kind", "entry", "node_type",
                    "value_literal", "cypher", "triples"}
MAIN_ALLOWED = {
    "node_type",
    "known_properties",
    "target_properties",
    "output_format",
    "examples",
    # Published DOLAP 2026 prompts: H names comma-separated ([PROPERTIES]) and the exact published user input.
    "properties_csv",
    "published_input",
    # Figure 2 prompts of the October 2026 draft on a built task set: the user input in the published format
    # (own properties as ``input:``, context properties as published context entries) and property descriptions.
    "paper_input",
    "property_notes",
    # Where each property of H comes from: its node and the path from the node of the task (render_target_provenance).
    "target_provenance",
}
# Each group needs one of its placeholders: the known properties, the properties to find, the output format.
REQUIRED_GROUPS = (
    {"known_properties", "published_input", "paper_input"},
    {"target_properties", "properties_csv"},
    {"output_format", "properties_csv"},  # the published prompts spell out the CSV format themselves
)
EXAMPLE_ALLOWED = {"node_type", "known_properties", "target_properties", "answer", "index",
                   "example_input", "answer_csv"}  # the published examples: `name: "value"` lines, CSV answer

DEFAULT_EXAMPLE = """Example {index}
Known properties of the {node_type}:
{known_properties}
Properties to find:
{target_properties}
Answer:
{answer}"""

_HOP = re.compile(r"(-\[[^\]]+\]->|<-\[[^\]]+\]-)")


@dataclass
class Template:
    path: Path
    system: str
    user: str
    example: str
    text: str  # the whole file, for hashing
    formats: dict[str, str] = dataclasses.field(default_factory=dict)  # FORMAT_SECTIONS present in the file

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()

    @property
    def uses_examples(self) -> bool:
        return "examples" in placeholders(self.system + self.user)


def placeholders(text: str) -> set[str]:
    """Names of the {placeholders} in a template text."""
    return {m.group(1) for m in PLACEHOLDER.finditer(text) if m.group(1)}


def fill(text: str, values: dict[str, str]) -> str:
    """Replace the {placeholders} of a template text; {{ and }} give literal braces."""
    def sub(m: re.Match) -> str:
        if m.group(0) == "{{":
            return "{"
        if m.group(0) == "}}":
            return "}"
        return values[m.group(1)]

    return PLACEHOLDER.sub(sub, text)


def _check_formats(path: Path, tpl: Template) -> None:
    f = tpl.formats
    for name, text in f.items():
        allowed = (PAPER_INPUT_ALLOWED if name == "PAPER_INPUT"
                   else PROPERTY_ALLOWED if name.endswith("_PROPERTY")
                   else {"node_type"} if name.startswith("NO_") else set())
        unknown = placeholders(text) - allowed
        if unknown:
            raise ConfigError(f"{path}: unknown placeholders in {name} {sorted(unknown)}; allowed: {sorted(allowed)}")
    paper_parts = {"OWN_PROPERTY", "CONTEXT_PROPERTY", "OWN_SEPARATOR", "CONTEXT_SEPARATOR", "NO_OWN", "NO_CONTEXT"}
    if paper_parts & set(f) and "PAPER_INPUT" not in f:
        raise ConfigError(f"{path}: {sorted(paper_parts & set(f))} only apply inside a PAPER_INPUT section")
    if "PAPER_INPUT" in f and "paper_input" not in placeholders(tpl.system + tpl.user):
        raise ConfigError(f"{path}: PAPER_INPUT section but no {{paper_input}} in SYSTEM or USER")
    if {"KNOWN_PROPERTY", "KNOWN_SEPARATOR"} & set(f) and "known_properties" not in placeholders(
            tpl.system + tpl.user + tpl.example):
        raise ConfigError(f"{path}: KNOWN_PROPERTY section but no {{known_properties}} in the template")


def strip_placeholders(text: str) -> str:
    """Template text as written by a human, without placeholders (for PFE)."""
    return fill(text, {name: "" for name in placeholders(text)})


def load_template(path: str | Path, allowed: set[str] | None = None, required_groups=None) -> Template:
    """``allowed``/``required_groups`` default to Strategy A's; Strategy B passes its own for plan/synthesis prompts."""
    allowed = MAIN_ALLOWED if allowed is None else allowed
    required_groups = REQUIRED_GROUPS if required_groups is None else required_groups
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    parts: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        marker = line.strip()
        if marker.startswith("### ") and marker[4:].strip() in SECTIONS:
            current = marker[4:].strip()
            if current in parts:
                raise ConfigError(f"{path}: section {current} appears twice")
            parts[current] = []
        elif current is None:
            parts.setdefault("USER", []).append(line)
        else:
            parts[current].append(line)
    section = {k: "\n".join(v).strip("\n") for k, v in parts.items()}
    formats = {k: section[k] for k in FORMAT_SECTIONS if k in section}
    tpl = Template(path, section.get("SYSTEM", ""), section.get("USER", ""), section.get("EXAMPLE", ""), text,
                   formats)
    _check_formats(path, tpl)
    main = placeholders(tpl.system) | placeholders(tpl.user)
    unknown = main - allowed
    if unknown:
        raise ConfigError(f"{path}: unknown placeholders {sorted(unknown)}")
    missing = [sorted(g) for g in required_groups if not g & main]
    if missing:
        raise ConfigError(f"{path}: missing required placeholders, one of each: {missing}")
    unknown = placeholders(tpl.example) - EXAMPLE_ALLOWED
    if unknown:
        raise ConfigError(f"{path}: unknown placeholders in EXAMPLE {sorted(unknown)}")
    if not tpl.user.strip():
        raise ConfigError(f"{path}: empty USER section")
    return tpl


# Labels -------------------------------------------------------------------


def path_label(path: str, property_name: str) -> str:
    """Human-readable label for a property reached by ``path`` (§5.3).

    ``Airport`` -> ``Airport name``;
    ``Airport-[IN]->City`` -> ``City (the Airport is IN this City) name``;
    ``Airport<-[HAS]-Country`` -> ``Country (this Country HAS the Airport) name``;
    ``Airport-[HAS_ROUTE]->`` -> ``HAS_ROUTE relationship of the Airport: distance``;
    longer paths -> ``Country (path: Airport-[IN]->City-[IN]->Country) name``.
    """
    tokens = [t for t in _HOP.split(path) if t != ""]
    if len(tokens) == 1:
        return f"{tokens[0]} {property_name}"
    if len(tokens) == 2:  # edge path: "<type><hop>"
        start, hop = tokens
        rel = hop.strip("-<>[]")
        direction = "incoming " if hop.startswith("<") else ""
        return f"{rel} {direction}relationship of the {start}: {property_name}"
    if len(tokens) == 3:
        start, hop, end = tokens
        rel = hop.strip("-<>[]")
        if hop.startswith("<"):
            return f"{end} (this {end} {rel} the {start}) {property_name}"
        return f"{end} (the {start} is {rel} this {end}) {property_name}"
    return f"{tokens[-1]} (path: {path}) {property_name}"


def target_labels(H: list[dict]) -> dict[str, str]:
    """``{label: prop_key}`` for H. Labels are property names, made unique with the path if needed."""
    names = [h["property_name"] for h in H]
    labels: dict[str, str] = {}
    for h in H:
        name = h["property_name"]
        label = name if names.count(name) == 1 else path_label(h["path"], name)
        if label in labels:  # same name and path, distinct prop_keys: fall back to the key itself
            label = h["prop_key"]
        labels[label] = h["prop_key"]
    return labels


# Rendering ----------------------------------------------------------------


def _value(v: Any) -> str:
    if isinstance(v, str):
        return v
    return json.dumps(v, ensure_ascii=False)


def property_fields(g: dict, node_type: str) -> dict[str, str]:
    """The values of {property}, {value}, ... for one property of G (OWN/CONTEXT/KNOWN_PROPERTY sections)."""
    return {
        "property": g["property_name"],
        "value": _value(g["value"]),
        "element": g["element_type"],
        "path": g["path"],
        "label": path_label(g["path"], g["property_name"]),
        "relationships": ", ".join(re.findall(r"\[([^\]]+)\]", g["path"])),
        "kind": context_entry(g)[0],
        "entry": str(context_entry(g)),
        "node_type": node_type,
        "value_literal": _literal(g["value"]),
        "cypher": cypher_pattern(g),
        "triples": triples(g),
    }


def _literal(v: Any) -> str:
    """A value as a Cypher / JSON literal: text quoted, numbers as they are."""
    return json.dumps(v, ensure_ascii=False)


def _hops(path: str) -> tuple[str, list[tuple[str, bool, str]]]:
    """``Airport-[OF]->City<-[HAS]-`` -> ("Airport", [("OF", True, "City"), ("HAS", False, "")]).

    Each hop is (relationship, outgoing?, type of the node reached); "" when the path ends on the relationship."""
    tokens = [t for t in _HOP.split(path) if t != ""]
    hops, i = [], 1
    while i < len(tokens):
        end = tokens[i + 1] if i + 1 < len(tokens) else ""
        hops.append((tokens[i].strip("-<>[]"), not tokens[i].startswith("<"), end))
        i += 2
    return tokens[0], hops


def _is_edge(g: dict) -> bool:
    """The property belongs to the last relationship of the path, not to a node."""
    hops = _hops(g["path"])[1]
    return bool(hops) and hops[-1][2] == ""


def cypher_pattern(g: dict) -> str:
    """One property of G as a Cypher pattern, with the node n of the task as ``n``."""
    start, hops = _hops(g["path"])
    props = f"{{{g['property_name']}: {_literal(g['value'])}}}"
    if not hops:
        return f"(n:{start} {props})"
    out, edge = f"(n:{start})", _is_edge(g)
    for k, (rel, outgoing, end) in enumerate(hops):
        last = k == len(hops) - 1
        r = f"[:{rel} {props}]" if last and edge else f"[:{rel}]"
        node = "()" if last and edge else f"(:{end} {props})" if last else f"(:{end})"
        out += (f"-{r}->" if outgoing else f"<-{r}-") + node
    return out


def _a(word: str) -> str:
    return ("an " if word[:1].lower() in "aeiou" else "a ") + word


def triples(g: dict) -> str:
    """One property of G as (subject, predicate, object) triples, one per hop."""
    start, hops = _hops(g["path"])
    prop, value = g["property_name"], _value(g["value"])
    subject, out = f"this {start}", []
    for rel, outgoing, end in hops:
        other = _a(end) if end else "a node"
        out.append(f"({subject}, {rel}, {other})" if outgoing else f"({other}, {rel}, {subject})")
        subject = f"that {end}" if end else other  # the same node, mentioned again
    if _is_edge(g):
        out.append(f"(that {hops[-1][0]}, {prop}, {value})")
    else:
        out.append(f"({subject}, {prop}, {value})")
    return ", ".join(out)


def _separator(formats: dict[str, str], name: str) -> str:
    return formats[name].replace("\\n", "\n") if name in formats else "\n"


def _write(G: list[dict], node_type: str, formats: dict[str, str], item: str, sep: str, default: str,
           empty: str | None = None) -> str:
    """G written with the template's ``item`` section, joined with its ``sep`` section."""
    if not G and empty is not None:
        return fill(formats.get(empty, "none"), {"node_type": node_type})
    return _separator(formats, sep).join(fill(formats.get(item, default), property_fields(g, node_type)) for g in G)


def render_known(G: list[dict], fmt: str, formats: dict[str, str] | None = None, node_type: str = "") -> str:
    """Render the given properties G as a JSON list or a bullet list, or with the template's KNOWN_PROPERTY."""
    if formats and "KNOWN_PROPERTY" in formats:
        return _write(G, node_type, formats, "KNOWN_PROPERTY", "KNOWN_SEPARATOR", "")
    if fmt == "json":
        return json.dumps(
            [{"property": path_label(g["path"], g["property_name"]), "value": g["value"]} for g in G],
            ensure_ascii=False,
            indent=1,
        )
    return "\n".join(f"- {path_label(g['path'], g['property_name'])}: {_value(g['value'])}" for g in G)


def render_targets(labels: dict[str, str]) -> str:
    """Render the hidden properties to recover as a bullet list."""
    return "\n".join(f"- {label}" for label in labels)


def render_output_format(labels: dict[str, str]) -> str:
    """JSON object showing the expected answer: one '<value or null>' per hidden property."""
    return json.dumps({label: "<value or null>" for label in labels}, ensure_ascii=False)


def render_examples(template: Template, examples: list[Example], fmt: str) -> str:
    """Render the few-shot examples with the template's example block."""
    block = template.example or DEFAULT_EXAMPLE
    rendered = []
    for i, ex in enumerate(examples, 1):
        labels = target_labels(ex.H)
        answer = json.dumps({label: ex.answers[key] for label, key in labels.items()}, ensure_ascii=False)
        rendered.append(
            fill(
                block,
                {
                    "index": str(i),
                    "node_type": ex.node_type,
                    "known_properties": render_known(ex.G, fmt, template.formats, ex.node_type),
                    "target_properties": render_targets(labels),
                    "answer": answer,
                    "example_input": "\n".join(f"{g['property_name']}: {_quoted(g['value'])}" for g in ex.G),
                    "answer_csv": "\n".join(f"{label}, {_plain(ex.answers[key])}" for label, key in labels.items()),
                },
            )
        )
    return "\n\n".join(rendered)


@dataclass
class Rendered:
    system: str | None
    user: str
    labels: dict[str, str]  # label -> prop_key, for parsing


def published_input(task: Task, with_context: bool) -> str:
    """The user message of the published run, stored in tasks.csv by ``tasks import-published``/``build-published``."""
    column = "published_input_context" if with_context else "published_input"
    text = task.meta.get(column)
    if not text:
        raise ConfigError(f"task {task.task_id}: no {column} column; build the tasks with `tasks import-published`")
    return text


def given(task: Task, G_origin: str) -> Task:
    """The task as the model sees it: with ``G_origin == "own"``, G keeps only n's own properties."""
    if G_origin == "all":
        return task
    own = [g for g in task.G if g.get("origin", "node" if g["path"] == task.node_type else "context") == "node"]
    return dataclasses.replace(task, G=own)


def _plain(v: Any) -> str:
    """A value as written in the published prompts: 672.0 -> 672."""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _quoted(v: Any) -> str:
    return f'"{v}"' if isinstance(v, str) else _plain(v)


def _is_own_entry(task: Task, g: dict) -> bool:
    return g.get("origin", "node" if g["path"] == task.node_type else "context") == "node"


def context_entry(g: dict) -> list:
    """A context property of G in the published format ``[kind, [relationships], element type, property, value]``."""
    rels = re.findall(r"\[([^\]]+)\]", g["path"])
    kind = "edge" if g["path"].endswith(("->", "-")) and not g["path"].endswith(g["element_type"]) else "node"
    return [kind, rels, g["element_type"], g["property_name"], g["value"]]


def paper_input(task: Task) -> str:
    """The user message of the published prompts, built from G: n's own properties as ``input: p:v,...`` and the
    context properties as published context entries; ``[NO_CONTEXT_ADDED]`` when G has none."""
    own = [g for g in task.G if _is_own_entry(task, g)]
    ctx = [context_entry(g) for g in task.G if not _is_own_entry(task, g)]
    lines = ["Here is the entity extracted from the database that you should seek information about:", "",
             "input: " + ",".join(f"{g['property_name']}:{g['value']}" for g in own), ""]
    lines.append(f"Here are some relationships and relationships information about this property in the graph: {ctx}."
                 if ctx else "context: [NO_CONTEXT_ADDED].")
    return "\n".join(lines)


def paper_input_from_template(task: Task, formats: dict[str, str]) -> str:
    """{paper_input} written with the template's PAPER_INPUT section (see the module docstring)."""
    own = [g for g in task.G if _is_own_entry(task, g)]
    ctx = [g for g in task.G if not _is_own_entry(task, g)]
    return fill(formats["PAPER_INPUT"], {
        "own_properties": _write(own, task.node_type, formats, "OWN_PROPERTY", "OWN_SEPARATOR",
                                 "- {property}: {value}", "NO_OWN"),
        "context_properties": _write(ctx, task.node_type, formats, "CONTEXT_PROPERTY", "CONTEXT_SEPARATOR",
                                     "- {label}: {value}", "NO_CONTEXT"),
        "node_type": task.node_type,
    })


def note_key(entry: dict, notes: dict[str, str]) -> str | None:
    """The key of ``notes`` that describes one property of H or G, None if there is none.

    A notes file can key a definition by node (``Airport.name``, ``City.name``: the element type, node or relationship,
    then the property name) or by property name only (``name``, as in airports.v2.yaml). The node key wins, so a
    property that exists on several nodes gets the definition of its own node."""
    name = entry["property_name"]
    for key in (f"{entry.get('element_type')}.{name}", name):
        if key in notes:
            return key
    return None


def render_property_notes(task: Task, notes: dict[str, str] | None) -> str:
    """Descriptions of the properties of H and G that have one (``property_notes`` in the config).

    One line per definition, written with the bare property name (``- name: ...``), in the order of H then G. A
    definition used by several properties of the task is written once."""
    if not notes:
        return ""
    found = {}  # notes key -> property name shown in the prompt, first occurrence kept
    for entry in task.H + task.G:
        key = note_key(entry, notes)
        if key is not None:
            found.setdefault(key, entry["property_name"])
    lines = [f"- {name}: {notes[key]}" for key, name in found.items()]
    return ("Notes on some properties:\n" + "\n".join(lines)) if lines else ""


def provenance(h: dict) -> str:
    """Where one property of H comes from, in words, with the path from the node of the task.

    ``Airport``                          -> ``a property of the Airport itself``;
    ``Airport-[OF]->City-[IN]->Country`` -> ``a property of a Country linked to the Airport (path: Airport-[OF]->City-[IN]->Country)``;
    ``Airport<-[ROUTE_TO]-``             -> ``a property of a ROUTE_TO relationship of the Airport (path: Airport<-[ROUTE_TO]-)``.
    """
    start, hops = _hops(h["path"])
    if not hops:
        return f"a property of the {start} itself"
    if _is_edge(h):
        return f"a property of {_a(hops[-1][0])} relationship of the {start} (path: {h['path']})"
    return f"a property of {_a(hops[-1][2])} linked to the {start} (path: {h['path']})"


def render_target_provenance(task: Task) -> str:
    """``{target_provenance}``: one line per property of H, ``- armed_forces: a property of a Country linked to ...``,
    with the bare property name, as in ``{properties_csv}``."""
    return "\n".join(f"- {h['property_name']}: {provenance(h)}" for h in task.H)


def render(template: Template, task: Task, examples_text: str, fmt: str, with_context: bool = False,
           notes: dict[str, str] | None = None) -> Rendered:
    """Render the system and user prompts of a task with a template (with or without context)."""
    labels = target_labels(task.H)
    needed = placeholders(template.system) | placeholders(template.user)
    values = {
        "node_type": task.node_type,
        "known_properties": render_known(task.G, fmt, template.formats, task.node_type),
        "target_properties": render_targets(labels),
        "output_format": render_output_format(labels),
        "examples": examples_text,
        "properties_csv": ",".join(h["property_name"] for h in task.H),
        "published_input": published_input(task, with_context) if "published_input" in needed else "",
        "paper_input": ("" if "paper_input" not in needed
                        else paper_input_from_template(task, template.formats) if "PAPER_INPUT" in template.formats
                        else paper_input(task)),
        "property_notes": render_property_notes(task, notes),
        "target_provenance": render_target_provenance(task) if "target_provenance" in needed else "",
    }
    system = _tidy(fill(template.system, values)) or None
    return Rendered(system, _tidy(fill(template.user, values)), labels)


def _tidy(text: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", text).strip()  # an empty {property_notes} leaves blank lines


def pfe_text(template: Template, examples_text: str) -> str:
    """Text a human wrote for this variant: template without placeholders, plus the examples (§5.6)."""
    parts = [strip_placeholders(template.system), strip_placeholders(template.user)]
    parts += [strip_placeholders(text) for text in template.formats.values()]  # written by hand too
    if examples_text:
        parts.append(examples_text)
    return "\n".join(p for p in parts if p.strip())


# Effort (METRICS.md §6) -------------------------------------------------------------


def task_effort_texts(task: Task, with_context: bool, published: bool) -> dict[str, str]:
    """What a person would type for one task besides the template: the entity's known values,
    the graph context, and the names of the properties to find."""
    targets = ",".join(h["property_name"] for h in task.H)
    if published:
        text = published_input(task, with_context)
        found = re.search(r"input:\s*(.*?)(?:\n\s*\n|$)", text, re.S)
        context = re.search(r"graph:\s*(.*\S)", text, re.S) if with_context else None
        return {
            "input": found.group(1).strip() if found else text.strip(),
            "context": context.group(1).rstrip(".").strip() if context else "",
            "targets": targets,
        }
    own = [g for g in task.G if g["path"] == task.node_type]
    rest = [g for g in task.G if g["path"] != task.node_type]
    return {"input": render_known(own, "list"), "context": render_known(rest, "list"), "targets": targets}


def text_sizes(texts: dict[str, str], tokenizer) -> dict[str, dict[str, int]]:
    """Characters, words and tokens of each text: the inputs of PFE, KLM and token amplification."""
    return {
        name: {"chars": len(t), "words": len(t.split()), "tokens": tokenizer.count(t) if t else 0}
        for name, t in texts.items()
    }
