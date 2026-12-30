"""Deterministic synthetic shop snapshot. Run with python -m backend.db.seed."""

from datetime import UTC, datetime, timedelta
from typing import Any

import sqlalchemy as sa

from . import schema as db
from .connection import engine

Snapshot = dict[sa.Table, list[dict[str, Any]]]
CATALOG = [
    ("Atlas backpack", 4500),
    ("Wave speaker", 6200),
    ("Mini charger", 1800),
    ("North jacket", 8500),
    ("Luna desk lamp", 3200),
    ("Orbit watch", 7200),
    ("Quiet keyboard", 5600),
    ("Steel bottle", 1250),
    ("Trail shoes", 6700),
    ("Pocket radio", 2400),
    ("Flex case", 900),
    ("Nova tablet", 29000),
]


def snapshot() -> Snapshot:
    rows: Snapshot = {table: [] for table in db.metadata.sorted_tables}
    products = rows[db.products]
    for i, (name, price) in enumerate(CATALOG):
        products.append(
            {
                "id": f"SKU-{i + 1:03}",
                "name": name,
                "price_paisa": price * 100,
                "stock": i * 3,
            }
        )

    for i in range(12):
        customer = f"CUS-{i + 1:03}"
        rows[db.customers].append(
            {"id": customer, "display_name": f"Shopper {i + 1:03}"}
        )
        for j, state in enumerate(("delivered", "shipped", "processing", "cancelled")):
            number = 1001 + 4 * i + j
            order = f"ORD-{number}"
            placed = datetime(2026, 1, 1, 12, tzinfo=UTC) + timedelta(days=i + 7 * j)
            rows[db.orders].append(
                {
                    "id": order,
                    "customer_id": customer,
                    "placed_at": placed,
                    "status": state,
                }
            )
            total = 0
            for k in range(1 + (j == 0)):
                item = products[(i + j + k) % len(products)]
                quantity = 1 + i % 2
                total += item["price_paisa"] * quantity
                rows[db.order_items].append(
                    {
                        "order_id": order,
                        "product_id": item["id"],
                        "quantity": quantity,
                        "unit_price_paisa": item["price_paisa"],
                    }
                )

            payment = ("captured", "captured", "pending", "failed")[j]
            rows[db.payments].append(
                {
                    "id": f"PAY-{number}",
                    "order_id": order,
                    "amount_paisa": total,
                    "status": payment,
                }
            )
            if state in ("shipped", "delivered"):
                delivered = placed + timedelta(days=3) if state == "delivered" else None
                transit = "delayed" if i % 2 else "in_transit"
                rows[db.shipments].append(
                    {
                        "id": f"SHP-{number}",
                        "order_id": order,
                        "tracking_code": f"DEMO-{number}",
                        "shipped_at": placed + timedelta(days=1),
                        "delivered_at": delivered,
                        "status": "delivered" if delivered else transit,
                    }
                )
            if state == "delivered":
                requested = placed + timedelta(days=5)
                rows[db.refund_requests].append(
                    {
                        "id": f"REF-{number}",
                        "order_id": order,
                        "requested_at": requested,
                        "reason": "Damaged on arrival",
                        "amount_paisa": total,
                        "idempotency_key": f"demo-return-{number}",
                        "status": "pending",
                    }
                )
                rows[db.support_tickets].append(
                    {
                        "id": f"TKT-{number}",
                        "order_id": order,
                        "customer_id": customer,
                        "subject": "Return review",
                        "created_at": requested,
                        "status": "waiting",
                    }
                )
    return rows


def seed(connection: sa.Connection) -> dict[str, int]:
    """Insert atomically in a caller-owned transaction. Never replace changed records."""
    connection.execute(sa.text("SELECT pg_advisory_xact_lock(314159)"))
    counts = {}
    for table, rows in snapshot().items():
        query = sa.select(table).order_by(*table.primary_key.columns)
        existing = connection.execute(query.limit(len(rows) + 1)).mappings().all()
        if existing:
            keys = [column.name for column in table.primary_key]
            expected = sorted(rows, key=lambda row: tuple(row[key] for key in keys))
            if existing != expected:
                raise ValueError(f"Unexpected data in {table.name}. Seed cancelled.")
        else:
            connection.execute(table.insert(), rows)
        counts[table.name] = len(rows)
    return counts


if __name__ == "__main__":
    with engine("admin").begin() as connection:
        counts = seed(connection)
    print(counts)
