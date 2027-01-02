"""Separate local maintenance and customer read connections."""

import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal

from dotenv import dotenv_values
from sqlalchemy import URL, Connection, Engine, create_engine, text


def engine(
    role: Literal["admin", "reader", "writer", "reviewer"], database: str = "cusort"
) -> Engine:
    key = f"CUSORT_{role.upper()}_PASSWORD"
    password = os.environ.get(key) or dotenv_values(".env").get(key)
    if not password:
        raise RuntimeError(f"Missing {key}. See docs/DATABASE.md.")
    url = URL.create(
        "postgresql+psycopg",
        username=f"cusort_{role}",
        password=password,
        host="127.0.0.1",
        port=55433,
        database=database,
    )
    return create_engine(
        url,
        hide_parameters=True,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5, "options": "-c statement_timeout=10000"},
    )


@contextmanager
def customer_read(reader: Engine, customer_id: str) -> Iterator[Connection]:
    """Bind a trusted identity for one transaction, including on pooled connections."""
    if reader.url.username != "cusort_reader":
        raise ValueError("Customer reads require the restricted database role")
    if not re.fullmatch(r"CUS-[0-9]{3,12}", customer_id):
        raise ValueError("Invalid customer ID")
    with reader.begin() as connection:
        connection.execute(
            text("SELECT set_config('cusort.customer_id', :id, true)"),
            {"id": customer_id},
        )
        yield connection
