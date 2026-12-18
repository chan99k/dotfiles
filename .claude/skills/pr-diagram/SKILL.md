---
name: pr-diagram
description: Use when writing or editing a pull request body and a diagram would help the reviewer see what changed and where before opening the diff. Picks at most two diagram types (layer change map, boundary flowchart, runtime flow, causal chain) by trigger and renders them as ASCII or mermaid. Triggers on "PR 다이어그램", "PR 본문에 그림", "pr diagram", or when composing a PR description for a change that spans several layers or adds a runtime path.
---

# PR Diagram

Attach an optional diagram under the PR Summary so a reviewer can answer
"what changed, and where" before opening the diff. Zero diagrams is a valid
outcome.

## Global rules

- At most 2 diagrams. If more triggers fire, keep the two with the highest impact.
- Zero is fine. A single-file or single-layer change needs no diagram; the diff is enough.
- Layer change map and boundary flowchart overlap. Usually include only one.
- A diagram is a candidate only when its own trigger fires.
- No prose after a diagram beyond a one-line legend. No code or diff excerpts.
- Unchanged components appear only when needed to show a boundary, never as the subject.
- Placement: directly under Summary, before the Changes list.
- Strip the shared package prefix from file paths.
- Do not count mermaid source, code fences or tables toward any PR prose length limit.
- Use plain ASCII punctuation in ASCII diagrams. No unicode arrows, no em dash.
- Text inside an ASCII code fence is English only. Write the Korean explanation
  outside the fence. GitHub draws Korean at a width other than two columns, so
  Korean inside a fence breaks the alignment. This rule does not apply to mermaid.

## Section menu

### 1. Layer change map (ASCII)

- Trigger: changed files are spread across 3 or more layers or modules.
- Render: ASCII tree. Dense and accurate for file lists; mermaid gets messy here.
- Contract: changed files only, grouped by layer. One marker per file
  (`[+]` added, `[~]` changed, `[>]` moved, `[-]` removed) and a summary of 10 characters or fewer.

````markdown
```
<layer-a>/<module>/   FooPolicy.kt        [+] new value rule
<layer-b>/<module>/   RegisterFoo.kt       [+] use case
<layer-c>/<module>/   FooController.kt     [+] bulk API
<layer-d>/<module>/   FooMapper.kt         [~] mapping fix
```
````

### 2. Boundary flowchart (mermaid)

- Trigger: the change crosses 2 or more layers.
- Render: mermaid `flowchart TB`.
- Contract: one `subgraph` per layer, ordered top to bottom by dependency direction.
  Changed nodes only, 8 or fewer, tests excluded. Label = component name plus
  `<br/>` and a summary of 10 characters or fewer. No signatures, routes,
  stereotypes or emoji. Mark change state with three `classDef` only
  (`added`, `changed`, `removed`). Dependency `-->`, implementation `-.->`.

````markdown
```mermaid
flowchart TB
  subgraph presentation
    C["FooController<br/>download endpoint"]:::added
  end
  subgraph application
    U["DownloadFooUseCase"]:::added
  end
  subgraph domain
    P["FooStorage<br/>add download"]:::changed
  end
  subgraph infrastructure
    A["CloudFooStorage<br/>implement download"]:::changed
  end
  C --> U --> P
  A -.-> P
  classDef added fill:#e6ffed,stroke:#2da44e
  classDef changed fill:#fff8e6,stroke:#d4a72c
  classDef removed fill:#ffebe9,stroke:#cf222e
```
````

### 3. Runtime flow (mermaid)

- Trigger: a new or changed runtime path exists (endpoint, event, batch job).
- Render: mermaid `flowchart TB` in call order. Use `sequenceDiagram` only with 4 or fewer participants.
- Contract: entry point to key collaborators only, 8 nodes or fewer. Changed
  components get `:::added` or `:::changed`. Omit branches, validation and detail logic.

````markdown
```mermaid
flowchart TB
  R[POST /api/foos] --> C["FooController"]:::added
  C --> U["RegisterFooUseCase"]:::added
  U --> S["SourceConverter<br/>port"]:::added
  U --> O["ObjectStorage<br/>upload"]:::changed
  classDef added fill:#e6ffed,stroke:#2da44e
  classDef changed fill:#fff8e6,stroke:#d4a72c
```
````

### 4. Causal chain (ASCII)

- Trigger: one decision (a domain decision or a schema change) causes several file changes.
- Render: ASCII causal arrows.
- Contract: state the root cause first in `[brackets]`; arrows run cause to effect.
  Skip pure refactors (moves and renames).

````markdown
```
[decision] field X: required on A -> optional on B
  A.kt ---removed--> B.kt ---added
     |                  |
     v                  v
  AEntity            BMapper
```
````

## Choosing quickly

| Situation | Pick |
|---|---|
| Many files across layers, want a file-level view | 1 |
| Same, but dependency direction matters | 2 |
| New endpoint, event or batch | 3 |
| One decision rippled through files | 4 |
| One file or one layer | none |
