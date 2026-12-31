# Read-only support tools

## Local walkthrough

Install Python dependencies using the [quick start](../README.md#quick-start). First-time users should follow the [database setup](DATABASE.md#first-start). For an existing Phase 3 volume, keep the original database passwords. From the repository root in PowerShell, run the following before starting the API.

```powershell
docker compose up -d --wait db
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m backend.db.seed
.venv\Scripts\python -m backend.demo
.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

The generator appends two random tokens to the ignored `.env` without replacing existing entries. Restart the API if the tokens change. These local bearer credentials represent fixed synthetic shoppers CUS-011 and CUS-012. Keep them private. Anyone with a token can read that demo shopper's data. They do not provide production authentication.

In a second PowerShell terminal, read the token into a variable without displaying it.

```powershell
$token = .venv\Scripts\python -c "from dotenv import dotenv_values; print(dotenv_values('.env')['CUSORT_TOKEN_011'])"
$headers = @{ Authorization = "Bearer $token" }
$body = @{ message = 'Track ORD-1042' } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/chat -Headers $headers -ContentType 'application/json' -Body $body | ConvertTo-Json -Depth 6
```

Alternatively use **Authorize** at [local Swagger UI](http://127.0.0.1:8000/docs) with the token value only. Never paste a token into the chat message. Use one reference at a time. The rate limit is ten requests per rolling minute per worker.

## Sample messages for CUS-011

| Message | Tool | Expected result |
| --- | --- | --- |
| Order status ORD-1042 | get_order_status | shipped |
| Track ORD-1042 | track_shipment | DEMO-1042 in transit |
| Stock SKU-002 | check_product_availability | Wave speaker, 3 in stock at PKR 6,200 |
| Payment ORD-1042 | get_payment_status | captured, without card or payment identifiers |
| Refund ORD-2041 | check_refund_eligibility | eligible for human review |
| Refund ORD-2042 | check_refund_eligibility | exactly 30 days, eligible for review |
| Refund ORD-2043 | check_refund_eligibility | expired at 31 days |
| Refund ORD-2044 | check_refund_eligibility | disputed, needs human review |
| Refund ORD-1041 | check_refund_eligibility | already pending |

Repeat the tracking request with CUSORT_TOKEN_012. The API returns the same guidance as for an unknown order and omits the result object. This prevents disclosure of whether another customer owns the reference.

## How a decision is made

The [router](../backend/routing.py) extracts one ORD or SKU reference and uses keywords to choose a validated call. Refund keywords take precedence over payment and tracking keywords. A bare order reference requests status. Multiple references require clarification. These rules cannot interpret every phrasing or multi-intent message. Without a recognized reference, the Phase 5 API routes most questions to the [public handbook](KNOWLEDGE.md). A short list of general messages still uses local classification and reviewed guidance. The model cannot issue SQL, pick a customer or authorize an operation.

The [tool executor](../backend/tools.py) validates the tool and reference, then runs the query with the verified identity under PostgreSQL row security. A repeatable-read transaction keeps the observations consistent across queries. Only validated fields are rendered in replies. A missing record and a database failure follow separate paths.

The [refund decision](../backend/refunds.py) is a whole-order simulation at **2026-02-10 12:00 UTC**. Time is fixed so examples remain reproducible. A request at delivery or up to exactly 30 elapsed days later is within the window. One microsecond later is outside it. Payment must be captured. Disputes require human review, and existing pending or approved requests block a fresh eligibility outcome. Multiple payments or split deliveries require manual review rather than guessing which transaction or delivery applies. A partial unique index independently limits each order to one pending request.

An eligible result requires human approval. No tool creates tickets, submits refund requests, transfers money or contacts a human. A later workflow must revalidate eligibility at submission and record the authorized decision. Until then, an escalation message indicates the need for a person only.
