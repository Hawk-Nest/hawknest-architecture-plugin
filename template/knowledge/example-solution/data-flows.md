# Example Solution — Data Flows & Classification

## Primary data flow

`<Trace the main end-to-end flow: where data enters, how it moves, where it rests.>`
[source: example-doc §8 Data Flow]

## Sequence diagram

```mermaid
sequenceDiagram
    actor User
    participant Web as Web App
    participant API
    participant DB as Database
    User->>Web: Submit request
    Web->>API: Forward (JSON/HTTPS)
    API->>DB: Persist
    DB-->>API: Ack
    API-->>Web: Result
    Web-->>User: Response
```
[source: example-doc §8 Data Flow]

## Data classification

`<Classify the data each flow carries — PII, payment data, confidential, public — and the`
`controls that apply (encryption in transit/at rest, masking, retention).>`
[source: example-doc §9 Data Classification]

## Cross-border / residency considerations

`<Where data is stored and processed; any residency or transfer constraints.>`
[GAP: data-residency constraints not documented — confirm with compliance]
