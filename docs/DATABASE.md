# Local shop database

The shop supports [read-only chat tools](TOOLS.md). These instructions use PowerShell from the project root, the Python 3.12 environment in the [quick start](../README.md#quick-start) and Docker Compose with Linux containers.

## First start

```powershell
uv pip install -r requirements.txt -r requirements-phase1.txt
.venv\Scripts\python -m backend.db.init_env
docker compose up -d --wait db
.venv\Scripts\python -m backend.db.access
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m backend.db.seed
.venv\Scripts\python -m alembic check
```

The credential generator creates two random passwords in the ignored `.env`. It refuses to replace an existing file. If you already use that file, supply two different strong random values under the names in [.env.example](../.env.example). Keep the same credentials for the lifetime of the volume. PostgreSQL reads the initialization settings and [reader role setup](../database/roles.sql) only on an empty volume. Editing the file will not rotate existing database passwords. Never publish the file, expanded Compose configuration or container environment.

The [Compose service](../compose.yaml) uses PostgreSQL 17 on `127.0.0.1:55433` with named volume `cusort_pgdata`. The pinned image tag was already cached on the development machine. A new machine may need an image download. Migration 0003 enables the vector extension for [handbook retrieval](KNOWLEDGE.md#local-setup). Downgrading 0003 removes the handbook table and leaves the shared extension installed. Check the port with `docker compose ps`. If unavailable, resolve any port conflict before starting.

For later sessions use `docker compose up -d --wait db` and run `python -m backend.db.access` before migration 0004, then apply new migrations. Use `docker compose stop db` to release memory while keeping records. Avoid removing the volume. Run the seed only for an empty or unchanged demo. It deliberately refuses a modified shop after submissions or decisions. Alembic tracks revisions in its own bookkeeping table.

## Read one order

This example deliberately omits a customer filter in the order query. PostgreSQL applies the reader's policy to both joined tables. The identity here simulates what an authenticated server would supply.

```powershell
@'
from sqlalchemy import select
from backend.db.connection import customer_read, engine
from backend.db.schema import orders, shipments

reader = engine("reader")
query = (select(orders.c.id, orders.c.status, shipments.c.tracking_code)
         .join(shipments).where(orders.c.id == "ORD-1042"))
for customer in ("CUS-011", "CUS-012"):
    with customer_read(reader, customer) as conn:
        print(customer, conn.execute(query).one_or_none())
'@ | .venv\Scripts\python -
```

The seeded database returned these results.

```text
CUS-011 ('ORD-1042', 'shipped', 'DEMO-1042')
CUS-012 None
```

The second result looks the same as a missing order. Applications must avoid disclosing whether a record belongs to another customer.

## Data and ownership

| Table | Rows | Meaning |
| --- | ---: | --- |
| customers | 12 | Synthetic aliases, no contact details |
| products | 12 | Shared prices and stock including an unavailable item |
| orders | 96 | Eight orders per shopper |
| order_items | 108 | Quantity and purchase-time price per product |
| payments | 96 | Simulated amounts and statuses without payment credentials |
| shipments | 72 | Demo tracking codes, shipping and delivery times |
| refund_requests | 12 | Pending requests with unique idempotency keys |
| support_tickets | 12 | Waiting cases linked to the correct shopper and order |

The [seed](../backend/db/seed.py) uses fixed UTC timestamps and deterministic IDs. Money is in integer paisa (100 per PKR). The payment amount is the sum of line quantities times their historical unit prices. The seed uses a PostgreSQL transaction and advisory lock. Running it twice preserves identical rows. Changed data in a nonempty table aborts the transaction instead of overwriting it.

Phase 4 extends the 228 original rows to 420. After applying migration 0002, rerun the seed once on unchanged Phase 3 data. It appends four delivered orders and their related rows per shopper, covering recent delivery, the exact deadline, expiry and a disputed payment. Modified rows cause a rollback. This snapshot does not define ground truth for all 120 benchmark scenarios.

## Trust boundary

- `cusort_admin` owns the local database. Use it only for maintenance, fixture loading and isolated tests. It bypasses row security.
- `cusort_reader` has SELECT on the eight shop tables and the public handbook table. Seven use row-level security. The catalog is shared. Child records are visible only through an order visible to the current customer.
- [customer_read](../backend/db/connection.py) sets the customer ID for one transaction. Commit and rollback both clear the setting before pool reuse. Without an ID, private tables return no rows.
- The application supplies the trusted identity. Anyone with the reader password and arbitrary SQL access could change that setting. Never expose database credentials or accept a customer identity from chat. Authentication and authorization remain separate work.

## Tests and migrations

```powershell
$env:CUSORT_TEST_DB = '1'
.venv\Scripts\python -m pytest -q
Remove-Item Env:CUSORT_TEST_DB
```

The [tests](../tests/test_database.py) create a uniquely named database on the local cluster, upgrade to head, downgrade to base, upgrade again, compare metadata and exercise the seed, constraints and read policies. Only the temporary database is dropped. With the variable unset, the fixture consistency test still runs and PostgreSQL tests are skipped.

For future schema changes edit [metadata](../backend/db/schema.py), generate an Alembic revision, then review the SQL and write any policy or grant changes explicitly. Schema comparison alone cannot verify row policies. Never test destructive downgrades on the demo database.

## Phase 7 storage

Revision 0004 links 12 seeded tickets and refunds and adds conversations, conversation turns, refund cases and audit events. Backfilling the links does not create historical staff decisions. Downgrading removes the new history and links. Exercise downgrade only on disposable databases. Cluster roles remain after a downgrade.

The shopper writer uses transaction-local customer identity and row policies. It can insert pending requests, waiting tickets, cases, history and submission events. The reviewer can read linked evidence and change only status columns on pending requests and waiting tickets. Both roles can append applicable audit events. Neither can alter or delete existing audit entries. No application role can issue a payment. See the [Phase 7 access guide](APPROVALS.md) before testing.
