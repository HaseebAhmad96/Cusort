# Persistent conversations and human review

Cusort can save a synthetic conversation, submit a confirmed whole-order request and resume the case after an authorized staff decision. No payment system is connected. This is a loopback demo with one staff identity. Use only synthetic text.

## Setup

Start with the [Python setup](../README.md#quick-start) and [database instructions](DATABASE.md#first-start) on a new machine. Existing Phase 6 installations keep their current volume and credentials. Run these commands from the project root before starting the API.

```powershell
docker compose up -d --wait db
.venv\Scripts\python -m backend.db.access
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m backend.demo
.venv\Scripts\python -m alembic check
.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

The access command creates two restricted PostgreSQL logins and a staff demo token. It appends missing generated credentials to the ignored local environment file. Run it before migration 0004, including before running the database tests. Never share credentials or dump the environment. A restart reloads credentials. The new endpoints do not require Qwen or embeddings. [Public handbook queries](KNOWLEDGE.md#local-setup) require a separate import.

## Walkthrough in Swagger

Open [local Swagger](http://127.0.0.1:8000/docs). In Authorize, use the value of `CUSORT_TOKEN_011` from the local environment file. Use the raw token in the bearer field. Only the staff review step uses `CUSORT_STAFF_TOKEN`. Log out of Swagger before changing identities. Keep tokens out of messages, URLs, screenshots and issue reports.

The following steps change the local demo records. To validate the same flow in a disposable shop instead, run the integration tests at the end of this page.

1. Send **POST /api/v1/conversations** with header `Idempotency-Key` set to `demo-conversation-01`. Copy the returned conversation ID.
2. Send **POST /api/v1/chat** with the JSON below, replacing the placeholder. Use key `demo-message-01`.

```json
{"conversation_id":"<conversation ID>","message":"Track ORD-2041"}
```

3. Send another turn in the same conversation with message “Can I return it?” and key `demo-message-02`. The graph checks eligibility. This step has no refund side effect.
4. Confirm submission using **POST /api/v1/refund-requests** with key `demo-submission-01` and the payload below. Save the returned refund and ticket IDs. The service calculates the full amount in paisa from the original items and verifies it against the captured payment.

```json
{
  "conversation_id": "<conversation ID>",
  "order_id": "ORD-2041",
  "reason": "Synthetic item arrived damaged",
  "confirmed": true
}
```

5. Ask “What happened to my refund?” with key `demo-message-03`. The request is pending. You can restart the API at this point.
6. Authorize as staff. Read **GET /api/v1/staff/approvals** and **GET /api/v1/staff/approvals/{refund_id}**. Inspect evidence before sending **POST /api/v1/staff/approvals/{refund_id}/decision** with key `demo-decision-01`.

```json
{"decision":"approved","reason":"Verified delivery, payment and order amount"}
```

7. Inspect **GET /api/v1/staff/tickets/{ticket_id}/audit**. A newly created and resolved case has six entries. Original seeded cases predate this log and have no invented history.
8. Switch back to the original shopper. Repeat the status question with a **new** key `demo-message-04` and verify the answer. Read **GET /api/v1/conversations/{conversation_id}/messages**, **GET /api/v1/tickets/{ticket_id}** and **GET /api/v1/refund-requests/{refund_id}**. The decision persists. The original messages remain historical snapshots.

## Request and response rules

- The base path is `/api/v1`. List conversations and tickets with `GET /conversations` and `GET /tickets`. All paginated endpoints return at most 50 entries. Supply a zero-based `offset` to continue. The history endpoint groups one customer message and assistant response into one turn.
- Ordinary chat without a conversation ID stays stateless. Saving a turn requires the authenticated owner and an idempotency key. The key is also mandatory for conversation creation, refund submission and decisions. Use 8–64 letters, digits, periods, underscores or hyphens. Use a fresh key per logical operation and reuse it only for an exact retry.
- Submission retries return the **original pending receipt** even after a later decision. Get the current status through the read endpoint. Keys are scoped by shopper and operation, by conversation for messages and by staff actor for decisions. Payload changes under a used key produce HTTP 409. Failed transactions do not consume a key.
- A linked conversation can resume a refund by its stored ID relationship. The shopper may omit the conversation when submitting. Such cases remain available through tickets and refund endpoints. If several cases match, use the ticket view. A conversation shows `waiting_review` while a linked case is pending and otherwise `active`. Its update time reflects its last saved turn.
- Reasons must contain 1–200 printable characters. A staff decision is either `approved` or `rejected`. Rejection requires a reason and can close an ineligible case. Submission and approval require the standard policy. A disputed payment cannot receive standard approval.
- HTTP 401 means no valid identity, 403 a wrong role, 404 an unavailable or hidden resource, 409 a conflict or blocked transition, 422 invalid input and 503 unavailable storage. The existing chat request budget still applies.

## Why retries are safe

A single transaction creates the request, waiting ticket, linked case and four audit entries. Transaction-scoped locks serialize key reuse and competing operations on the same order. A partial unique index also prevents two pending requests. The staff transaction locks the pending request, rechecks the evidence and updates both statuses before appending the decision and closure events. A failure rolls back the whole command.

The standard 30-day deadline is inclusive at **submission time**. For example, a timely return stays timely even if the staff queue delays the review. The decision still checks the current captured amount, item total, delivery, ownership links and other requests. The pending row being reviewed is excluded from the duplicate check. Eligibility uses the fixed shop clock from [Phase 4](TOOLS.md). Conversation and audit timestamps use actual database time.

## Verification and limits

```powershell
$env:CUSORT_TEST_DB='1'
.venv\Scripts\python -m pytest -q tests/test_support.py tests/test_memory.py
.venv\Scripts\python -m evaluation.context
```

The demo stores customer text and response JSON in local PostgreSQL. Context is bounded to three recent turns. Retention of saved history is unbounded until a later retention policy is implemented. The input filter rejects some obvious credential shapes and cannot detect every secret. The database roles trust the API to supply an authenticated identity. Keep database credentials private and restrict the server to loopback. A public deployment needs production identity, abuse controls, retention and operational monitoring.

A staff decision changes the linked records. The next matching customer question triggers the LangGraph resume node. No background notifications, payment transfers or full graph checkpoints are created. The React interface belongs to Phase 8.
