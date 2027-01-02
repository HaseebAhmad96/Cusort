"""Bind only a verified principal to each short application transaction."""

import hashlib
import re
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import uuid4

import sqlalchemy as sa
from fastapi import HTTPException

from backend.db import schema as db


def identifier(prefix: str) -> str:
    return prefix + "-" + uuid4().hex[:26]


def digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def lock(conn: sa.Connection, key: str) -> None:
    conn.execute(
        sa.text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": key}
    )


@contextmanager
def transaction(pool: sa.Engine, principal: str) -> Iterator[sa.Connection]:
    staff = principal == "STAFF-001"
    role = "cusort_reviewer" if staff else "cusort_writer"
    if pool.url.username != role or not (
        staff or re.fullmatch("CUS-[0-9]{3,12}", principal)
    ):
        raise RuntimeError("Wrong application role")
    with pool.begin() as conn:
        if not staff:
            conn.execute(
                sa.text("SELECT set_config('cusort.customer_id',:owner,true)"),
                {"owner": principal},
            )
        yield conn


def require_conversation(conn: sa.Connection, conversation_id: str) -> None:
    if not conn.scalar(
        sa.select(db.conversations.c.id).where(db.conversations.c.id == conversation_id)
    ):
        raise HTTPException(404, "Conversation unavailable.")


def conflict() -> HTTPException:
    return HTTPException(409, "Conflicting request or changed review state.")
