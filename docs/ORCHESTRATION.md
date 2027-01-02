# Phase 6 walkthrough

This page describes the Phase 6 stateless path. For conversations, review queues, submissions and approval decisions added in Phase 7, use the [current walkthrough](APPROVALS.md).

The customer can now ask for several related checks in one message. The local API chooses an ordered list of read tasks, verifies each result and returns one reply. The graph only lives for the duration of that request.

## Try it locally

Follow [database and demo token setup](TOOLS.md) and [handbook setup](KNOWLEDGE.md#local-setup). From the project root update the Python environment and start one local worker.

```powershell
uv pip install -r requirements.txt -r requirements-phase1.txt
.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open [Swagger](http://127.0.0.1:8000/docs). Use Authorize with the demo token for CUS-011 from the private local environment file. Keep the token out of the message. Send a POST to `/api/v1/chat`.

```json
{"message":"Is ORD-2041 eligible for a refund and what is the return window?"}
```

Inspect the response in this order.

1. **Events** record the supervisor, billing, knowledge and verification stages. These are completed steps in the JSON response. Live streaming is deferred.
2. **Lookups** contain the order-specific decision. The customer's identity comes from the token. The model has no authority over ownership.
3. **Citations** identify the handbook passages supporting the general rule.
4. **Review required** means a person needs to decide. There is no ticket, payment or approval write.

Repeat with CUS-012. The order lookup should be indistinguishable from an unknown order. Public handbook guidance remains available. Without a valid token a plan containing any shop lookup fails before the first task.

Try “Track ORD-1042 and check if I paid for it” for two live reads, or “What is the capacity of the Steel bottle and how big is the Atlas backpack?” without authorization for two public searches.

## Read the code

| File | Responsibility |
| --- | --- |
| [main.py](../backend/main.py) | Validate input, rate-limit, authenticate, inject request dependencies and invoke the graph |
| [plan.py](../backend/workflow/plan.py) | Detect references, separate clauses, resolve ambiguity and enforce the task budget |
| [graph.py](../backend/workflow/graph.py) | Compile the graph, run specialists sequentially and handle outages |
| [verify.py](../backend/workflow/verify.py) | Check returned IDs, record types, excerpts and source versions, then renumber citations |
| [workflows.py](../evaluation/workflows.py) | Exercise the HTTP route, observe lookups and score each ticket independently |

The graph is a state machine. The supervisor writes a list of tasks. Each worker appends one result. The next edge uses the number of completed results as the cursor. When it equals the task count, the graph verifies completion and ends. Every database call runs through the original allowlist and scoped reader. Model classification can select a public answer path in the basic graph. It never generates SQL, changes the plan budget or selects an owner.

## Limits and failure behavior

- Up to three tasks, including at most two handbook queries. The explicit four-tool ceiling is currently dominated by the three-task cap. More than one order reference triggers clarification.
- At most one classifier call in each implemented path, within the two-call ceiling. No automatic retries. Eight graph supersteps maximum. A 45-second overall timeout complements the existing classifier and SQL deadlines. Background native operations may finish after cancellation.
- Single-result replies retain the original fields. Multi-part replies have optional `lookups` and `citations`. The top-level intent describes the first part. Read the events and all results to understand the other parts.
- An unavailable service contributes an explicit unavailable message if another task can complete. A total outage returns HTTP 503. Invalid evidence stops the response with HTTP 502. A mismatched reference never becomes an answer.
- The public API accepts only a message. Workflow selection is a server-side factory option for evaluation. Logs and events exclude raw messages, query text, credentials and references. Hosted tracing is disabled around graph execution.
- English patterns are intentionally limited. Long or unusual phrasing may trigger the wrong lookup. Similarity and source validation cannot guarantee relevance. Separate tool calls have separate read transactions and can observe changes between reads. No durable memory, staff queue or write path exists yet.

## Reproduce the comparison

Use both local models and the unchanged synthetic shop. Stop the standalone API to reduce contention. The evaluator runs FastAPI in-process and starts the loopback classifier, so no demo token files are needed by the runner. Use the [Phase 1 download instructions](../README.md#quick-start) for Qwen.

```powershell
.venv\Scripts\python -m evaluation.workflows phase5
.venv\Scripts\python -m evaluation.workflows basic
.venv\Scripts\python -m evaluation.workflows enhanced
```

The default is development. For reproduction only, add `--split test` to each command at the frozen revision in [the evaluation report](EVALUATION.md#phase-6-results). Keep outputs under the ignored results directory. The original Phase 1 conversation test split is reserved for Phase 9.
