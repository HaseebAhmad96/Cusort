"""Reconnect a conversation to verified references and durable refund status."""

import asyncio
import re
from dataclasses import dataclass, replace

import sqlalchemy as sa
from fastapi import HTTPException

from backend.db.schema import cases, refund_requests, turns
from backend.knowledge.answer import clarify, guard
from backend.routing import REFERENCE
from backend.schemas import ChatResponse
from backend.workflow.graph import Context, execute

from .contracts import Case
from .reviews import CASES
from .storage import conflict, digest, lock, require_conversation, transaction


@dataclass(frozen=True)
class Snapshot:
    cursor: int
    previous: list[dict]
    replay: ChatResponse | None = None
    resume: Case | None = None
    ambiguous: bool = False


def status_question(message: str) -> bool:
    return bool(
        re.search(r"\b(refund|request|ticket|review)\b", message, re.IGNORECASE)
        and re.search(
            r"\b(status|decision|happened|approved|rejected|progress|update|pending|resolved)\b",
            message,
            re.IGNORECASE,
        )
    )


def prior(conn: sa.Connection, cid: str, key: str, message: str) -> ChatResponse | None:
    item = conn.execute(
        sa.select(turns.c.message, turns.c.response).where(
            turns.c.conversation_id == cid, turns.c.request_key == key
        )
    ).one_or_none()
    if item is None:
        return None
    if item.message != message:
        raise conflict()
    return ChatResponse.model_validate(item.response)


def read(pool: sa.Engine, owner: str, cid: str, message: str, key: str) -> Snapshot:
    with transaction(pool, owner) as conn:
        require_conversation(conn, cid)
        replay = prior(conn, cid, key, message)
        if replay:
            return Snapshot(0, [], replay=replay)
        recent = list(
            conn.execute(
                sa.select(turns)
                .where(turns.c.conversation_id == cid)
                .order_by(turns.c.id.desc())
                .limit(3)
            ).mappings()
        )
        cursor = recent[0]["id"] if recent else 0
        if status_question(message) and not guard(message):
            refs = {r.upper() for r in REFERENCE.findall(message)}
            if len(refs) > 1:
                return Snapshot(cursor, recent, ambiguous=True)
            stmt = CASES.where(cases.c.conversation_id == cid)
            if refs:
                stmt = stmt.where(cases.c.order_id == next(iter(refs)))
            linked = list(
                conn.execute(
                    stmt.order_by(refund_requests.c.requested_at.desc()).limit(2)
                ).mappings()
            )
            if len(linked) == 1:
                return Snapshot(cursor, recent, resume=Case.model_validate(linked[0]))
            return Snapshot(cursor, recent, ambiguous=True)
        return Snapshot(cursor, recent)


def resolve(message: str, history: list[dict]) -> str | None:
    """Return None for an ambiguous follow-up. Never derive authority from a turn."""
    if REFERENCE.search(message) or guard(message):
        return message
    follow = re.search(
        r"\b(it|that|this|same|its|my order|my payment|my parcel|my package)\b",
        message,
        re.IGNORECASE,
    )
    if not follow or not re.search(
        r"\b(return\w*|refund\w*|paid|pay\w*|charge\w*|track\w*|where|deliver\w*|ship\w*|status|stock|available|price|cost\w*)\b",
        message,
        re.IGNORECASE,
    ):
        return message
    references = set()
    verified = set()
    for turn in history:
        references.update(ref.upper() for ref in REFERENCE.findall(turn["message"]))
        response = turn["response"]
        for part in [response, *response.get("lookups", [])]:
            record = part.get("result") or {}
            reference = record.get("order_id") or record.get("sku")
            if reference:
                verified.add(reference)
    if len(references | verified) != 1 or len(verified) != 1:
        return None
    ref = next(iter(verified))
    product = bool(
        re.search(r"\b(stock|available|price|cost\w*)\b", message, re.IGNORECASE)
    )
    if product != ref.startswith("SKU-"):
        return None
    expanded = f"{message} {ref}"
    return expanded if len(expanded) <= 500 and len(expanded.encode()) <= 600 else None


def save(
    pool: sa.Engine,
    owner: str,
    cid: str,
    message: str,
    key: str,
    cursor: int,
    response: ChatResponse,
) -> ChatResponse:
    with transaction(pool, owner) as conn:
        lock(conn, "turn:" + cid)
        replay = prior(conn, cid, key, message)
        if replay:
            return replay
        latest = (
            conn.scalar(
                sa.select(sa.func.max(turns.c.id)).where(turns.c.conversation_id == cid)
            )
            or 0
        )
        if cursor != latest:
            raise conflict()
        conn.execute(
            turns.insert()
            .inline()
            .values(
                conversation_id=cid,
                customer_id=owner,
                message=message,
                request_key=key,
                response=response.model_dump(mode="json", exclude_none=True),
            )
        )
        return response


async def chat(
    runner, ctx: Context, pool: sa.Engine, cid: str, message: str, key: str
) -> ChatResponse:
    if not ctx.owner:
        raise HTTPException(401, "A valid demo token is required.")
    hashed = digest(key)
    state = await asyncio.to_thread(read, pool, ctx.owner, cid, message, hashed)
    if state.replay:
        return state.replay
    text = resolve(message, state.previous)
    if state.resume:
        response = await execute(runner, message, replace(ctx, resume=state.resume))
    elif state.ambiguous or text is None:
        response = clarify()
        response.reply = "Please specify one order or product reference, or check the corresponding support ticket."
    else:
        response = await execute(runner, text, ctx)
    return await asyncio.to_thread(
        save, pool, ctx.owner, cid, message, hashed, state.cursor, response
    )
