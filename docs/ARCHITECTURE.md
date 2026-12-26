# Architecture

## Phase 1

```mermaid
flowchart LR
    CSV[Scenario] --> Input[Conversation and fault notice]
    Input --> Model[Single local model]
    Model --> Output[Intent, proposed action and reply]
    CSV --> Labels[Expected intent and action]
    Labels --> Score[Exact comparison]
    Output --> Score
    Score --> Log[Local JSONL run and summary]
```

The runner evaluates the final turn. Earlier turns are fixed so different systems see the same history. It cannot read order records, write tickets or issue refunds. One call produces both labels and a response. The scorer receives the labels separately.

## Planned application

```mermaid
flowchart TD
    UI[React chat and staff dashboard] --> API[FastAPI session and role checks]
    API --> Graph[LangGraph structured routing]
    Graph --> K[Knowledge search]
    Graph --> O[Order lookup]
    Graph --> R[Refund rules]
    K --> DB[(PostgreSQL and pgvector)]
    O --> DB
    R --> P[Pending approval]
    P --> DB
    API --> Staff[Authorized decision and revalidation]
    Staff --> DB
    Graph --> Check[Evidence and outcome checks]
    Check --> Events[Server-sent events]
    Events --> UI
```

Use deterministic branches for permissions, policy arithmetic and writes. A model can propose a next step. The backend must authorize and validate it. Store pending approvals durably so a human decision can resume work in a separate request. Keep model selection separate from routing. Start with one verified provider and add fallbacks only when justified.
