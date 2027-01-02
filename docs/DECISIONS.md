# Engineering decisions

## Independent implementation

The reference README and LICENSE disagree. Build from the product requirements in a new Git history. Credit the architectural reference. Do not use upstream source or benchmark it without appropriate permission.

## Evaluate first

Freeze synthetic conversations before building tools. The first comparison measures routing and proposed next steps. Correct decisions can coexist with inaccurate replies, so later review must score grounded facts and actual database outcomes separately.

## Local inference for Phase 1

Use [Qwen2.5 0.5B Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) under Apache 2.0 and [llama.cpp](https://github.com/ggml-org/llama.cpp) under MIT. Download public weights once, anonymously, subject to [Hub rate limits](https://huggingface.co/docs/hub/en/rate-limits). No hosted inference, sign-up, payment details or metered endpoint. Keep model files local. Small quantized weights allow CPU testing but limit reasoning quality. Rebaseline if the comparison model changes.

## Keep the held-out split untouched

Cases are public for reproducibility. Avoid tuning prompts against test labels or running the test split before all comparison systems are frozen. Public availability prevents a claim of blind evaluation.

## Phase 2 model boundary

Reuse the pinned model checksum and process launcher from the benchmark. FastAPI starts one private llama.cpp process per worker. An asynchronous HTTP client ignores environment proxies and sends requests only to that process. A classifier protocol lets tests supply a substitute without starting the model. Startup reads the model file and may take several seconds.

Phase 1 revealed invented shipment facts and an unsafe request for payment details. Limit the model to a category and serve reviewed text until authoritative tools exist. This sacrifices conversational flexibility. The API is a different experiment from the baseline, which generated its own replies. Keep both paths separate.

## Phase 3 local relational storage

Use [PostgreSQL](https://www.postgresql.org/about/licence/) in the existing [personal and educational Docker Desktop environment](https://docs.docker.com/subscription-billing/desktop-license). The cached PostgreSQL 17 image ran locally without account creation, card details or cloud billing. Its pgvector extension stays inactive. Local storage costs disk and memory but leaves cloud quotas untouched.

SQLAlchemy Core keeps joins and transactions explicit. Alembic owns versioned schema changes. Keep purchase prices on order items so changing the catalog cannot change an old order. Separate maintenance and read credentials. Transaction-local identity and row policies help prevent accidental cross-customer reads. The trusted backend still needs to authenticate callers before selecting a customer.

## Phase 4 controlled lookups

Use explicit references and a small keyword router for the five read tools. This saves a model call and keeps SQL and identities under application control. It trades away flexibility for ambiguous or compound requests. Two local bearer tokens stand in for authenticated customers. They are suitable only for a loopback demo.

Use the approved 30-day policy with a fixed UTC simulation clock, inclusive deadline, captured payment and human approval. A dispute always needs human review. Treat uncertain payment or delivery histories conservatively. A PostgreSQL partial unique index protects against concurrent pending duplicates with distinct idempotency keys. No ticket, approval or refund is created by these checks.

## Phase 5A evidence and evaluation

Use one short section per passage so a reviewer can follow a citation and the evaluator can count missing evidence. Keep all public sections searchable in both splits. Separate development and test questions by target section to reduce leakage from near paraphrases. This tests new questions over a known handbook. It cannot establish performance on unseen stores or policies.

## Infrastructure remains provisional

Check provider terms, regional access, signup, limits and licensing before adopting external services. Vercel Hobby, Neon, Render and hosted inference are candidates only. Benchmark cold starts, bundle size, connection limits and request duration before committing to a host.

## Phase 5 retrieval and answer selection

Use exact cosine search for chat. It had the highest development Recall@5, MRR@5 and Hit@1. BM25 was faster and hybrid did not justify its additional work. Keep both comparison paths reproducible. Defer reranking until more diverse data reveals a retrieval bottleneck.

The small local generator contradicted the human approval rule in a development probe. Return complete quoted sections with versioned citations. This sacrifices natural synthesis and can miss part of a question. Cosine similarity below 0.40 abstains. Below 0.50 require lexical overlap too. A second passage must be related by category or SKU, within 0.15 of the best hit, at least 0.43 and either add query terms or be within 0.06. These are development heuristics, not calibrated probabilities. Explicit safety and ambiguity rules can preempt search.

## Phase 6 coordination

Run [LangGraph](https://pypi.org/project/langgraph/1.3.6/) locally with Python 3.12, pinned to 1.3.6 under MIT. Anonymous package installation and local graph execution worked on the development machine. No service registration, cloud plan, payment details or hosted quota. The package installs a LangSmith client transitively. Disable tracing per invocation. Local CPU and memory are the practical limits.

Keep the existing Phase 5 router as a server-selected comparison. Compare a basic supervisor that uses Qwen to route general messages with a sequential graph that plans bounded reads from explicit references and independent questions. Both use the same authenticated tools, embedding model, corpus and local classifier. The enhanced path handles common requests deterministically and reserves classification for a short list of generic utterances. This makes routes auditable and limits cost. It also makes behavior sensitive to phrasing. No independent generative model per worker or autonomous financial actions.

An agent can recommend review. Durable staff assignment and idempotent decisions require separate approval in Phase 7.

## Phase 7 persistent approvals

Use the existing PostgreSQL server and a pair of limited application roles. Keep administrative credentials for setup and migrations. Trusted bearer credentials distinguish two demo shoppers and one reviewer. No new hosted service is involved. The single local staff identity is insufficient for public deployment.

Store three turns of working context per read while retaining complete history. Recover a durable business case from linked request and ticket records. Avoid duplicating business state in a second checkpoint store. Re-entry occurs on a follow-up request. This design supports the current workflow but cannot resume arbitrary instructions mid-execution.

Apply the inclusive deadline at submission so queue time cannot invalidate a timely request. Recheck current ownership, payment status, totals, delivery evidence and prior requests before staff approval. Record explicit reasons and terminal status in one transaction. Standard approvals exclude exceptions and disputes. Only synthetic outcomes exist.
