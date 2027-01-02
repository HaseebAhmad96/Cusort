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

## Phase 2 local API

```mermaid
flowchart LR
    Input[POST /api/v1/chat] --> Validation[Pydantic message checks]
    Validation --> Budget[Rate and concurrency limits]
    Budget --> Provider[Classifier interface]
    Provider --> Qwen[Local llama.cpp]
    Qwen --> Label[Validated intent]
    Label --> Reply[Reviewed guidance]
```

For generic messages, the model receives only the current message and fixed instructions. Its output must contain exactly one allowed intent. A wrong classification can still lead to irrelevant guidance. No session is stored and no authorization decision relies on the model.

| Route | Contract |
| --- | --- |
| GET /health | API liveness, independent of model availability |
| GET /docs and /openapi.json | Local Swagger UI and machine-readable schema |
| POST /api/v1/chat | JSON object with only a message string. Returns intent, reply and optional tool and result fields |

After trimming whitespace, input must contain 1–500 characters and at most 600 UTF-8 bytes. One worker accepts one active chat and ten attempts per rolling minute. No retries. Inference has a 15-second deadline and a 32-token output limit. Database connect and statement timeouts are 5 and 10 seconds respectively. The shared local budget resets on restart.

| Status | Meaning |
| --- | --- |
| 401 | Missing or invalid demo token for a tool lookup |
| 422 | Invalid request, with no input echoed |
| 429 | Busy or rate limited. Respect Retry-After in seconds |
| 502 | Invalid shop record or model prediction |
| 503 | Local inference or database unavailable |
| 504 | Inference deadline exceeded |

## Phase 3 local PostgreSQL

```mermaid
erDiagram
    CUSTOMERS ||--o{ ORDERS : places
    CUSTOMERS ||--o{ SUPPORT_TICKETS : opens
    ORDERS |o--o{ SUPPORT_TICKETS : concerns
    ORDERS ||--o{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : identifies
    ORDERS ||--o{ PAYMENTS : records
    ORDERS ||--o{ SHIPMENTS : ships
    ORDERS ||--o{ REFUND_REQUESTS : receives
```

The eight business tables live in a separate local container. A composite foreign key prevents a ticket from referring to someone else's order. PostgreSQL policies constrain the reader's access to orders and their children. The [database guide](DATABASE.md) explains the transaction boundary, demonstration and test isolation.

## Phase 4 read-only tools

```mermaid
flowchart TD
    Chat[Validated chat message] --> Route{Reference routing}
    Route -->|None| Model[General classification]
    Route -->|Ambiguous or restricted| Stop[Clarify or decline]
    Route -->|Single reference| Token[Verify demo bearer token]
    Token --> Scope[Restricted read transaction]
    Scope --> Product[Catalog]
    Scope --> Order[Visible order]
    Order --> Status[Order, shipment or payment status]
    Order --> Policy[Deterministic refund check]
    Product --> Answer[Validated result and reviewed reply]
    Status --> Answer
    Policy --> Answer
```

The [tools walkthrough](TOOLS.md) covers access, examples, policy decisions and limitations. No model is involved in explicit record lookup, authorization or policy arithmetic.

## Phase 5A knowledge and evaluation

The [Markdown handbook](KNOWLEDGE.md) defines public synthetic evidence. A separate evaluation file maps questions to section IDs and expected facts. Only questions may reach retrieval. The evaluator compares ranked IDs with the labels afterward. The API retains Phase 4 precedence for explicit order and SKU references.

## Phase 5 public retrieval

```mermaid
flowchart LR
    Files[Markdown] --> Import[Validate and embed with MiniLM]
    Import --> DB[(PostgreSQL vector table)]
    Input[Chat] --> Route{Reference or general question}
    Route -->|ORD or SKU| Tool[Authenticated tool path]
    Route -->|Greeting or general order| Classifier[Local classifier]
    Route -->|Handbook question| Guard[Restrict, clarify or search]
    Guard --> Query[Normalize and embed query]
    Query --> Search[Exact cosine search]
    DB --> Search
    Search --> Check[Check against local handbook]
    Check --> Reply[Quote with citations or abstain]
```

Only the ingestion command uses administrative credentials. The service reads public sections as the reader without any customer identity. A missing or changed section fails closed with HTTP 503. The chat worker compares database metadata and bodies with the local snapshot loaded at startup. This full scan is affordable for 45 passages. A larger collection would need a different integrity check and indexed search.

The API exposes optional `evidence_action` and `citations` fields. Numbered paragraphs map to citation entries in order. Each entry includes a passage ID, document title, heading and version. Unsupported and unclear questions return no citations. A restricted request can return the existing restricted response instead. Raw text never selects a SQL operation through the handbook path. No knowledge result enters an LLM prompt in production.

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

## Phase 6 LangGraph

```mermaid
flowchart TD
    API[FastAPI and token validation] --> Plan[Supervisor]
    Plan --> Next{Next task}
    Next --> Orders[Orders and shipments]
    Next --> Billing[Payments and refund checks]
    Next --> Knowledge[Stock or public handbook]
    Next --> General[General classification]
    Orders --> Check[Validate result]
    Billing --> Check
    Knowledge --> Check
    General --> Check
    Check --> Next
    Next -->|No tasks left| Final[Combine results and citations]
    Final --> Reply[Response and redacted events]
```

The [orchestration walkthrough](ORCHESTRATION.md) describes the current API. The earlier diagrams document previous stages. Each specialist is a bounded graph node with an allowlist of operations. State contains the message, plan, partial responses and events. A separate immutable runtime context supplies validated identity and local dependencies. No checkpoint is stored. LangGraph conditional edges advance the task cursor. An authorization or verification failure stops the run. A service outage can yield partial evidence.

## Phase 7 durable state

```mermaid
flowchart TD
  C[Authenticated shopper] --> Chat[Saved chat]
  Chat --> H[(Conversation turns)]
  Chat --> G[LangGraph]
  C --> S[Explicit confirmed submission]
  S --> V[Check ownership, deadline, captured amount and prior cases]
  V --> T[(Pending request, waiting ticket and audit)]
  A[Authenticated staff] --> R[Lock and revalidate]
  T --> R
  R --> D[(Decision, resolved ticket and audit)]
  D --> F[Next scoped status question]
  F --> G
  G --> Output[Verified response]
```

The graph has no write tool. A [dedicated API](APPROVALS.md) owns the transitions. The database stores an atomic pair of customer input and assistant response per turn. A bounded window resolves prior references from verified results. Explicit IDs take priority. A new request verifies access again. Foreign keys link the same shopper to the conversation, order and ticket. The refund and ticket statuses are the persistent workflow state. A fresh graph invocation can enter the resume node using a single matching case supplied through trusted runtime context.

The writer never holds an open transaction across model inference. A cursor check and transaction lock prevent a stale response from being appended after another turn. Retry conflicts with a fresh read. The API supports one active chat per worker.
