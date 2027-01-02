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

## Phase 4 complete

- Added five database-backed [read tools](TOOLS.md) to chat. Local demo tokens bind requests to two synthetic shoppers. General questions still use the local classifier.
- Applied revision 0002 and extended the verified shop snapshot from 228 to 420 rows. Rerunning the seed preserved counts. The eligibility check uses a fixed demo clock and never submits or approves refunds.
- Passed 60 tests with PostgreSQL enabled. Live HTTP checks covered all tools, both shoppers and the generic model path. The temporary API stopped after verification.
- Disputes and eligible returns require human review. Actual tickets, approvals and financial writes remain out of scope. Demo tokens are local credentials only.

## Phase 5A complete

- Created [eight handbook files](KNOWLEDGE.md) with 45 sections covering all 12 products. Checked public model access and package availability without installing dependencies.
- Froze 60 retrieval cases and verified target references, split isolation and input integrity. All 67 tests passed with PostgreSQL enabled. Ruff lint and format checks passed.
- No retrieval experiment has run. The original 80 held-out conversations remain reserved. Chat behavior is unchanged.

## Phase 5B–5E complete

- Verified MiniLM and installed the CPU runtime. Migration 0003 and repeatable ingestion produced 45 sections. The second import updated zero and the shop remained at 420 rows.
- Compared BM25, cosine and hybrid search. Selected vector search using development results. An unsafe Qwen generation probe led to cited excerpts for chat.
- Froze the configuration at `d02c4ec` and evaluated the separate 20-question retrieval split. [Results and failures](EVALUATION.md#phase-5-results) include 18/20 complete evidence or fallback outcomes. The original 80 held-out **conversation** cases remain reserved.
- All 78 tests passed with PostgreSQL enabled. Ruff and migration checks passed. A temporary live HTTP server verified local citations, fallbacks, tool isolation and the classifier, then shut down.

## Phase 6 complete

- Froze 60 new orchestration cases and compared the prior router, basic graph and enhanced graph. Published [per-case outcomes](phase6-scores.csv) and [limitations](EVALUATION.md#phase-6-results).
- Added the supervisor, scoped specialist nodes, bounded sequential routing, evidence checks, redacted events and partial failure reporting. The [walkthrough](ORCHESTRATION.md) covers setup and use.
- A separate live check revealed four paraphrase gaps. Corrected missing-reference handling, payment and tracking vocabulary and disclosure of missing carrier data. Verified the fixes with a temporary HTTP server, then shut it down. All 100 tests passed with PostgreSQL enabled. Alembic reported no drift.
- No sensitive writes, persistent sessions or new external services. The original 80 conversation cases remain reserved for Phase 9.

## Phase 7 complete

- Migrated the local demo to 0004 with separate shopper and staff database roles. Linked all 12 original request and ticket pairs without changing the original decisions.
- Added persisted conversation turns, bounded follow-ups, ticket history, confirmed submissions, a staff queue, evidence revalidation, audit events and a LangGraph resume node. See [setup and example](APPROVALS.md).
- All 128 tests passed with PostgreSQL enabled. Alembic reported no drift. A temporary shop and two sequential live servers verified persistence, denial of cross-customer reads, approval and audit history. The temporary shop was removed.
- The [reference checks](EVALUATION.md#phase-7-verification) reached 16/16 after a vocabulary correction. The original 80 held-out conversation cases remain reserved. No new external service or real payment processing.

## Next gate

Await Phase 8 planning and approval for the React and TypeScript customer and staff dashboard. Show real workflow events, ticket history and pending decisions. Keep local credentials off the public web.
