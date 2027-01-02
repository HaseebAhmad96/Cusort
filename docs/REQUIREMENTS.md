# Product requirements

Cusort serves a simulated online shop. A customer needs a correct answer or a recorded next step. A support representative needs enough evidence to decide pending cases.

## MVP acceptance criteria

| Journey | Observable result |
| --- | --- |
| Track an order | Return the authenticated customer's shipment status. Reject cross-customer reads without revealing order existence. |
| Ask about products or policies | Retrieve approved evidence, cite supporting passages and ask for clarification or abstain on insufficient evidence. |
| Request a refund | Check ownership, payment and return conditions in code. Create one pending request per idempotency key. Only authorized staff can record a decision after revalidation. |
| Follow up | Restore customer-scoped history and ticket status across restarts. A second session cannot access another customer's records. |
| Handle failures | Report unavailable evidence honestly. Escalate disputes and policy exceptions. Never fabricate a successful action. |
| Observe operations | A React dashboard shows chat, actual workflow events, tickets and pending decisions. Measure outcomes with the evaluation suite. |

## Constraints

Use synthetic customers, products, payments, shipments, orders, refunds and tickets only. No live payment integration. Validate input and structured model outputs. Keep secrets server-side. Separate user text and retrieved content from privileged instructions. Enforce role checks, audit writes, cap rate and token use, bound timeouts and retries, and test negative paths.

Spend PKR 0. Any mandatory card, billing activation, paid fallback or unverified usage policy blocks service adoption. Recheck each service before deployment. Record reproducible results and limitations.

## Phase 1 acceptance

Freeze 120 labeled conversations in 11 categories, with disjoint 40/80 splits. Test label isolation, malformed output handling and scoring. Run a local single-model development benchmark with recorded conditions. Reserve held-out evaluation for the comparison phase.

## Phase 2 acceptance

Start FastAPI locally, serve health and interactive documentation, validate both chat input and model output, and permit a test classifier without model credentials. Limit inference attempts, concurrency, tokens and time. Return explicit errors without exposing prompts or private exception details. Exercise real local inference and run automated tests offline.

## Phase 3 acceptance

Start a local PostgreSQL instance, migrate eight related business tables, reproduce synthetic data without duplicates and reject invalid records. Test the restricted reader against different customer identities, missing context, pooled connections and attempted writes. Verify both migration directions on a disposable database. Keep the chat endpoint independent.

## Phase 4 acceptance

Expose five validated read tools via chat. Enforce shopper ownership and return indistinguishable results for missing and hidden orders. Separate database failure from empty results. Require captured payment, delivery within 30 elapsed days and human approval for refunds. Prevent duplicate pending requests and flag disputes for staff. Verify exact time boundaries, access control and the absence of sensitive writes. See [policy details](TOOLS.md).

## Phase 5A acceptance

Cover eight handbook topics and all 12 seeded products. Freeze 60 original retrieval cases with explicit expected facts, clarification and abstention labels. Ensure all references resolve, target IDs are disjoint across splits, and no original conversation cases change. Verify local model availability before adoption.

## Phase 5B–5E acceptance

Verify local weights, encode all sections, enforce restricted reads and synchronize changed or removed passages atomically. Compare keyword, vector and hybrid retrieval on fixed evidence. Support category and SKU filters. Quote verifiable sources or decline to answer. Preserve authenticated tool routing, test failure paths and publish measured results with missed targets. No document or model can authorize a write.

## Phase 6 acceptance

Freeze 60 new workflow scenarios before tuning. Compare the Phase 5 endpoint with a single-specialist graph and a bounded enhanced graph on identical local fixtures. Keep authentication, ownership and writes outside model control. Exercise multi-intent routing, redacted traces, clarification, unsupported questions, wrong references, outages and budgets. Report routing, tool choice, completion, model calls and latency with denominators and missed targets. Preserve the original 80 held-out conversations.

## Phase 7 acceptance

Persist customer-scoped conversations and follow-up context while keeping stateless chat available. Require confirmed submissions, deterministic revalidation, reviewer credentials and a reason for each decision. Commit ticket and audit writes atomically. Replay identical operations safely and reject changed payloads or competing terminal decisions. Verify restart, customer isolation, payment changes, rollback and audit history on local synthetic data. Never initiate a real payment.
