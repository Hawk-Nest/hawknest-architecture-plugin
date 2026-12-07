# Example Solution — System Context (C4 Level 1)

> Worked scaffold. Rename this folder to your first real solution, replace every
> `[source: example-doc §…]` with a real citation (the cited `id` must exist in
> `knowledge/manifest.json`), and route every unknown to `gaps.md`.

## Overview

`<One paragraph: what the system is and the business problem it solves.>`
[source: example-doc §1 Overview]

## Actors and external systems

`<Who/what interacts with the system — users, upstream/downstream systems, regulators.>`
[source: example-doc §2 Actors]

## System context diagram

```mermaid
C4Context
    title System Context — Example Solution
    Person(user, "End User", "Consumes the service")
    System(sys, "Example Solution", "The system being documented")
    System_Ext(ext, "External System", "Upstream/downstream dependency")
    Rel(user, sys, "Uses")
    Rel(sys, ext, "Integrates with")
```
[source: example-doc §3 Context]

## Business context and drivers

`<Why this system exists — drivers, constraints, regulatory scope. If the corpus only shows`
`what was built and not why, declare it.>`
[GAP: rationale not documented in the as-built corpus — confirm with the architect]
