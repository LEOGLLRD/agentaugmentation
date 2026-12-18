# Zero shot

File name: `zero_vN_TYPE_vM.txt`
- `vN` = **prompt version**: how the SYSTEM text (instructions) is written.
- `TYPE_vM` = **type version**: how the data is given (Cypher, triples...) and the sentence introducing it.
- No `TYPE_vM` (`zero_vN.txt`) = the data is given in the paper's format (`{paper_input}`), with the type v0 sentence.

`zero_v0.txt` is the baseline: the paper's prompt, with 3 fixes ("# Identity", "given properties", the type
sentence on its own line).

A prompt file is made of:

```
### SYSTEM
# Identity
<first sentence: the role, same in every file>
<type sentence: depends on the TYPE version>

# Instructions
<rules 1, 2, (3): depend on the PROMPT version>
{property_notes}

# Output format
<same in every file>
### USER
{paper_input}
### PAPER_INPUT ...        <- how the data is written: depends on the TYPE (absent for zero_vN.txt)
```

## Prompt
It defines how the sentences are written. For example in one there is a sentence and in the other no.
The same prompt version has the same SYSTEM text whatever the type (except the type sentence).

### V0 (baseline)
1. From the input node passed by the user (property:value pairs), infer the most likely real-world entity and its
   entity class (Person, Organization, Location, Product, Country). The entity can be either nodes or relationship
   between two real-world entities.
2. Find trustworthy and recent values for the following properties of this entity: {properties_csv}. ...
3. Do not include any other property and do not include information that already exists in the input.

### V1 = V0 with:
- rule 1 without "(property:value pairs)" (it only fits the paper's format);
- rule 1 without the entity class "and its entity class (Person, Organization, ...)".

### V2 = V1 with:
- "real-world" removed (twice, in rule 1);
- rule 3 removed.

### V3 = V2 with:
- rule 2 without "of this entity" (the models read it as: the property must be one of the input node itself, and
  abstain on a property of its country);
- a new rule 3: the given properties can come from a different node than the properties to find, then one line per
  property to find with its node and its path from the input node (`{target_provenance}`), e.g.
  `- armed_forces: a property of a Country linked to the Airport (path: Airport-[OF]->City-[IN]->Country)`, or
  `- name: a property of the Airport itself`; when it is another node, find the value of that node.

V3 exists for every type version, as V0, V1 and V2.

All files have quotes around the properties (`"{properties_csv}"`), except the baseline `zero_v0`, left as in the paper.

## Type
It defines the data type, how the data is given (Cypher, Triples, etc).
The type changes 2 things: the data format (USER part) and the type sentence in `# Identity`.
Version numbers are per type: cypher v1 and triples v1 are not the same sentence.

### Type sentence
- v0 (all types): "These attributes will be transformed into property:value pairs in a property-graph database."
  (the paper's sentence, kept even when the data is not given as property:value pairs)
- cypher v1: "These attributes will be given to you with Cypher from property-graph database."
- triples v1: "These attributes will be given to you as (subject, predicate, object) triples."

### Data format (same for every version of a type)
- no type (`zero_vN`): the paper's format, a list of property:value pairs and relationships.
- entityinfo: the paper's format with other wording ("Information coming from the entity itself: ...").
- cypher: Cypher patterns, `(n:Airport {name: '...', ...})` then one pattern per neighbour.
- triples: `(this Airport, name, "...")`, one triple per property.
- lines: one sentence per property, `- the Airport reached by ... has city = ...`.

## Files

Every prompt version (V0, V1, V2, V3) exists for every type version: 28 files.

| Type | Type v0 sentence | Type v1 sentence |
|---|---|---|
| paper format | `zero_v0`, `zero_v1`, `zero_v2`, `zero_v3` | - |
| cypher | `zero_v0_cypher_v0`, `zero_v1_cypher_v0`, `zero_v2_cypher_v0`, `zero_v3_cypher_v0` | `zero_v0_cypher_v1`, `zero_v1_cypher_v1`, `zero_v2_cypher_v1`, `zero_v3_cypher_v1` |
| triples | `zero_v0_triples_v0`, `zero_v1_triples_v0`, `zero_v2_triples_v0`, `zero_v3_triples_v0` | `zero_v0_triples_v1`, `zero_v1_triples_v1`, `zero_v2_triples_v1`, `zero_v3_triples_v1` |
| lines | `zero_v0_lines_v0`, `zero_v1_lines_v0`, `zero_v2_lines_v0`, `zero_v3_lines_v0` | - |
| entityinfo | `zero_v0_entityinfo_v0`, `zero_v1_entityinfo_v0`, `zero_v2_entityinfo_v0`, `zero_v3_entityinfo_v0` | - |

To see the effect of the prompt alone, compare files in the same cell (same type, same type version).
To see the effect of the type sentence alone, compare `zero_vN_TYPE_v0` with `zero_vN_TYPE_v1` (same N).
