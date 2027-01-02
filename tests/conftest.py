"""Run with CUSORT_TEST_DB=1 against the local Compose instance."""

import os
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from psycopg import sql

from backend.db.connection import engine
from backend.db.seed import seed, snapshot

COUNTS = {
    "customers": 12,
    "products": 12,
    "orders": 96,
    "order_items": 108,
    "payments": 96,
    "shipments": 72,
    "refund_requests": 12,
    "support_tickets": 12,
}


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
                assert not sa.inspect(connection).has_table("handbook_sections")
                assert not set(sa.inspect(connection).get_table_names()).intersection(
                    COUNTS
                )
                command.upgrade(config, "head")
                command.check(config)
                for table, rows in snapshot(legacy=True).items():
                    connection.execute(table.insert(), rows)
                assert seed(connection) == COUNTS
            yield admin, reader
        finally:
            reader.dispose()
            admin.dispose()
            driver.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
