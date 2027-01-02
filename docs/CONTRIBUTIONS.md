# Provenance and contributions

Haseeb Ahmad owns the product direction and supervises development. Codex assists with planning, implementation, tests and documentation.

[Syed Sarim Abbas's E-Commerce AI Customer Support Agent](https://github.com/SyedSarimAbbas/E-Commerce-AI-Customer-Support-Agent) was studied as an architectural reference. Its public design includes specialist routing, supervisor review, product search and a React chat interface. Its [license](https://github.com/SyedSarimAbbas/E-Commerce-AI-Customer-Support-Agent/blob/ad5869f8868c8f652b76ca55608e281f665b29e7/LICENSE) reserves rights. Cusort has an independent Git history and uses no source files, prompts, datasets or assets from that repository.

Phase 1 adds original synthetic cases, an offline benchmark runner, deterministic scoring, tests and an evaluation protocol. External model weights are downloaded separately. No upstream performance results or business savings are claimed. See [architecture](ARCHITECTURE.md) for planned implementation.

Phase 2 adds the FastAPI service, validated classifier interface, local Qwen integration, reviewed reply templates, inference limits, offline Swagger UI and API tests. The original Phase 1 benchmark and its frozen data remain unchanged.

Phase 3 adds the Compose database, separate local credentials, SQLAlchemy metadata, Alembic migration, deterministic shop fixture, customer-scoped read transactions and integration tests on disposable PostgreSQL databases.

Phase 4 connects chat to five read-only tools. It adds typed results, deterministic reference routing, demo bearer identities, refund eligibility rules, a pending-request uniqueness constraint, expanded fixtures and tests for isolation, failure and time boundaries.

Phase 5A adds eight original synthetic handbook documents, 60 labeled retrieval questions, a validated benchmark loader and integrity tests. The handbook uses existing shop names and refund rules. Other specifications and policies are fictional fixtures.

Phase 5B–5E adds a checksum-verified local embedding pipeline, PostgreSQL vector migration, repeatable ingestion, BM25, exact vector search, RRF, metadata filters, cited extractive chat replies, model failure analysis and reproducible [retrieval scores](phase5-scores.csv). MiniLM weights and tokenizer remain external. The shop rules and retrieval evaluation are independently authored.

Phase 6 adds two independently built LangGraph workflows, typed request plans, scoped specialist operations, result checks, redacted events, partial failure handling and a 60-case orchestration benchmark. The preserved Phase 5 path and the basic graph are Cusort baselines. No upstream source or performance measurements were used.

Phase 7 adds scoped conversation history, reference resolution, customer and staff database roles, linked refund cases, durable tickets, idempotent commands, staff review, append-only application audit history, LangGraph resumption, concurrency and rollback tests, and a local [approval walkthrough](APPROVALS.md).
