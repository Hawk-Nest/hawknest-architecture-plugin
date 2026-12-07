# Example Solution — Containers (C4 Level 2)

## Container inventory

`<List each deployable/runnable unit: apps, services, datastores, with its technology.>`
[source: example-doc §4 Components]

## Container diagram

```mermaid
C4Container
    title Container Diagram — Example Solution
    Person(user, "End User")
    System_Boundary(b, "Example Solution") {
        Container(web, "Web App", "TypeScript/React", "UI")
        Container(api, "API", "Python/FastAPI", "Business logic")
        ContainerDb(db, "Database", "PostgreSQL", "Persistent state")
    }
    Rel(user, web, "Uses", "HTTPS")
    Rel(web, api, "Calls", "JSON/HTTPS")
    Rel(api, db, "Reads/writes", "SQL")
```
[source: example-doc §4 Components]

## Technology choices

`<Runtime, framework, datastore, deployment target per container.>`
[source: example-doc §5 Technology]

## Deployment topology

`<Environments, scaling, where each container runs.>`
[GAP: production topology not described in the corpus — confirm deployment owner]
