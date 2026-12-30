# Project progress

## Phase 1 complete

- Established an independent project, documentation and Git workflow.
- Froze 120 synthetic scenarios and tested prompt isolation, scoring, downloads and split integrity.
- Verified the local model and ran all 40 development cases once on CPU. [Measurements and limitations](EVALUATION.md) include important factual and safety failures.
- All 11 pytest cases and Ruff checks passed. No hosted API, paid service or real customer data was used.
- The 80 held-out cases remain unrun.

## Phase 2 complete

- Added a local FastAPI service, interactive documentation, strict message and intent schemas, a replaceable classifier and bounded local inference.
- All 29 tests passed, including 18 new API and provider checks. Ruff lint and formatting passed.
- Started Uvicorn with the verified Qwen model and checked health, OpenAPI, Swagger assets, invalid input and three synthetic chat requests. The server shut down after verification.
- No database, authentication, transaction tools, hosted API, public deployment or stored conversation history. The model selects an intent and reviewed text supplies the reply.

## Next gate

Await explicit Phase 3 approval for local PostgreSQL, synthetic fixtures and customer-scoped database tests. Keep agent tools and refund rules for Phase 4.
