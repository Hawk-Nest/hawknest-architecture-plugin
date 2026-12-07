---
name: c4-mermaid
description: Author C4 model architecture documentation (Context / Container / Component) with Mermaid diagrams, grounded in cited corpus sources. Use when producing context.md, containers.md, integrations.md, or data-flows.md for a solution in knowledge/<solution>/, or when the user asks for a C4 diagram, system context, container diagram, or architecture doc.
---

# C4 + Mermaid authoring

Produce C4-model architecture docs where **every statement is cited** `[source: file §section]`
or routed to `gaps.md` with a `[GAP: ...]` flag. The provenance hook enforces this; write to
pass it on the first try.

## Levels → files (in knowledge/<solution>/)

- `context.md` — **C4 L1 System Context**: the system, its users/personas, and external systems.
- `containers.md` — **C4 L2 Container**: deployable/runnable units (apps, services, stores, queues).
- `integrations.md` — integration points (APIs, files, events) with direction, protocol, auth.
- `data-flows.md` — data flows end to end, each with a **data classification** (PCI / PSD2 /
  internal / public). Any flow carrying card or payment data MUST carry a PCI/PSD2 note.

## Document skeleton (every section needs a citation or a gap flag)

```
# <Solution> — <Level>

## Overview
<one paragraph> [source: <corpus-folder>/<file> §<heading>]

## <Element>
<what it is / does — as-built only> [source: ...]
<intent/why ONLY if a source documents it, else:> [GAP: rationale not documented]
```

## Mermaid

Use `C4Context` / `C4Container` where supported, else a plain `graph TD`. Keep diagrams as the
*illustration* of cited prose — the prose carries the citations, never invent boxes the sources
don't support.

```mermaid
C4Context
  title System Context — <Solution>
  Person(arch, "Architect")
  System(sys, "<Solution>", "<one-line, cited in prose>")
  System_Ext(ext, "<External system>")
  Rel(arch, sys, "uses")
  Rel(sys, ext, "integrates via <protocol>")
```

## Rules

- As-built ≠ rationale. Never write *why* unless a source says why; otherwise `[GAP: ...]`.
- Cite by the corpus path you actually read, e.g. `<corpus-folder>/<subfolder>/<file>`.
- Add new sources to `knowledge/manifest.json` (human-approved) before citing them.
