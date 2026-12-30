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

## Phase 3 complete

- Started PostgreSQL 17.8 on loopback port 55433 using the cached image. Created eight related tables and seeded 228 synthetic rows twice without duplicates.
- Confirmed the reader could retrieve ORD-1042 for CUS-011 and saw no matching record for CUS-012. Tested commit and rollback cleanup, denied writes and rejected invalid relationships.
- All 41 tests passed with the PostgreSQL suite enabled. Alembic reported no metadata drift. Verified downgrade and upgrade on a temporary database and confirmed its removal.
- See [database setup and limitations](DATABASE.md). The API still uses reviewed replies. No hosted service, real data or live payments were introduced.

## Next gate

Await explicit Phase 4 approval for controlled order and shipment lookup, inventory checks and deterministic refund eligibility. Define the synthetic policy and test-time clock first. Defer sensitive actions and human approval to their own gate.
