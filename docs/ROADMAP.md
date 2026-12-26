# Roadmap

Each phase requires separate approval. Before implementation, agree on the trade-offs and the observable exit condition. See [progress](PROGRESS.md) for the current gate.

| Phase | Deliverable | Exit condition |
| --- | --- | --- |
| 1 | Synthetic evaluation and single-model baseline | Frozen splits, passing scorer tests and measured development run |
| 2 | FastAPI and model interface | Validated requests, bounded calls, safe errors and tests without hosted credentials |
| 3 | PostgreSQL fixtures | Repeatable synthetic data and isolated customer queries |
| 4 | Tools and policy rules | Order retrieval, explicit failures and tested eligibility boundaries |
| 5 | Knowledge retrieval | Compare keyword, vector and hybrid search against labeled passages |
| 6 | LangGraph | Route tasks and compare with a basic independent multi-agent workflow |
| 7 | Approval and persistence | Resume sessions, enforce roles and prevent duplicate writes |
| 8 | React and TypeScript | Complete customer and staff journeys with live events |
| 9 | Evaluation | Freeze systems, run held-out comparisons and publish failure analysis |
| 10 | Deployment and portfolio | Verify no-card terms, demo, setup and measured limitations |

Defer reranking, multiple providers, advanced dashboards and cancellation workflows until measurements justify their cost.
