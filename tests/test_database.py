"""Run with CUSORT_TEST_DB=1 against the local Compose instance."""

import os
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from psycopg import sql

from backend.db import schema as db
from backend.db.connection import customer_read, engine
from backend.db.seed import seed, snapshot

COUNTS = {
    "customers": 12,
    "products": 12,
    "orders": 48,
    "order_items": 60,
    "payments": 48,
    "shipments": 24,
    "refund_requests": 12,
    "support_tickets": 12,
}


def test_snapshot_is_reproducible_and_balances():
    data = snapshot()
    assert data == snapshot()
    assert {table.name: len(rows) for table, rows in data.items()} == COUNTS
    for payment in data[db.payments]:
        total = sum(
            line["quantity"] * line["unit_price_paisa"]
            for line in data[db.order_items]
            if line["order_id"] == payment["order_id"]
        )
        assert payment["amount_paisa"] == total
    assert all(row["status"] == "pending" for row in data[db.refund_requests])


@pytest.fixture(scope="module")
def database():
    if os.environ.get("CUSORT_TEST_DB") != "1":
        pytest.skip("Set CUSORT_TEST_DB=1 to run local PostgreSQL tests")
    name = "cusort_test_" + uuid4().hex
    admin = engine("admin", name)
    reader = engine("reader", name)
    # Only the fresh, randomly named database is migrated, rolled back and dropped.
    with (
        engine("admin", "postgres")
        .connect()
        .execution_options(isolation_level="AUTOCOMMIT") as control
    ):
        driver = control.connection.driver_connection
        driver.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            with admin.begin() as connection:
                config = Config("alembic.ini")
                config.attributes["connection"] = connection
                command.upgrade(config, "head")
                command.downgrade(config, "base")
                assert not set(sa.inspect(connection).get_table_names()).intersection(
                    COUNTS
                )
                command.upgrade(config, "head")
                command.check(config)
                assert seed(connection) == COUNTS
            yield admin, reader
        finally:
            reader.dispose()
            admin.dispose()
            driver.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


def test_repeat_seed_and_reject_modified_data(database):
    admin, _ = database
    with admin.connect() as conn:
        assert seed(conn) == COUNTS
        conn.execute(db.products.update().values(stock=123))
        with pytest.raises(ValueError, match="Unexpected data"):
            seed(conn)
        assert conn.scalar(sa.select(db.products.c.stock)) == 123


@pytest.mark.parametrize(
    ("table", "values", "code"),
    [
        (db.products, {"stock": -1}, "23514"),
        (db.order_items, {"quantity": 0}, "23514"),
        (db.orders, {"status": "bad"}, "23514"),
        (db.orders, {"customer_id": "CUS-999"}, "23503"),
        (db.payments, {"amount_paisa": 0}, "23514"),
        (db.refund_requests, {"idempotency_key": "duplicate"}, "23505"),
        (db.shipments, {"status": "delivered", "delivered_at": None}, "23514"),
        (db.support_tickets, {"customer_id": "CUS-001"}, "23503"),
    ],
)
def test_invalid_records(database, table, values, code):
    admin, _ = database
    with admin.connect() as conn, pytest.raises(sa.exc.IntegrityError) as error:
        conn.execute(table.update().values(**values))
    assert error.value.orig.sqlstate == code


def test_customer_scope_and_pool_reset(database):
    admin, reader = database
    with pytest.raises(ValueError, match="restricted"), customer_read(admin, "CUS-001"):
        pytest.fail("Privileged connection accepted")
    with pytest.raises(ValueError, match="Invalid"), customer_read(reader, ""):
        pytest.fail("Missing identity accepted")

    private = [table for table in db.metadata.sorted_tables if table is not db.products]
    for i in (1, 2):
        customer = f"CUS-{i:03}"
        with customer_read(reader, customer) as conn:
            pid = conn.scalar(sa.text("SELECT pg_backend_pid()"))
            assert conn.scalars(sa.select(db.customers.c.id)).all() == [customer]
            assert (
                conn.scalar(sa.select(sa.func.count()).select_from(db.products)) == 12
            )
            expected = {f"ORD-{1001 + 4 * (i - 1) + j}" for j in range(4)}
            assert set(conn.scalars(sa.select(db.orders.c.id))) == expected
            for table in private:
                rows = conn.execute(sa.select(table)).mappings().all()
                assert len(rows) == COUNTS[table.name] // 12
                for row in rows:
                    if "customer_id" in row:
                        assert row["customer_id"] == customer
                    if "order_id" in row:
                        assert row["order_id"] in expected
        with reader.connect() as conn:
            assert conn.scalar(sa.text("SELECT pg_backend_pid()")) == pid
            for table in private:
                assert conn.execute(sa.select(table)).first() is None


def test_reader_cannot_write_and_rollback_clears_identity(database):
    _, reader = database
    with (
        pytest.raises(sa.exc.ProgrammingError) as error,
        customer_read(reader, "CUS-001") as conn,
    ):
        conn.execute(db.orders.update().values(status="cancelled"))
    assert error.value.orig.sqlstate == "42501"
    with reader.connect() as conn:
        assert conn.execute(sa.select(db.orders)).first() is None
