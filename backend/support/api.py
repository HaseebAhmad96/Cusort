"""Explicit customer and staff actions. Identity only comes from bearer credentials."""

from dataclasses import dataclass
from typing import Annotated

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.db.schema import cases, conversations, refund_requests, turns
from backend.demo import identify

from . import reviews
from .contracts import (
    Case,
    Conversation,
    Decision,
    Event,
    Identifier,
    Review,
    Submission,
    Ticket,
    Turn,
)
from .storage import digest, identifier, lock, require_conversation, transaction

router = APIRouter(prefix="/api/v1", tags=["History and approvals"])
bearer = HTTPBearer(auto_error=False)
Key = Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9._-]{8,64}$")]
Offset = Annotated[int, Query(ge=0, le=100000)]


@dataclass(frozen=True)
class Access:
    pool: sa.Engine
    principal: str

    def begin(self):
        return transaction(self.pool, self.principal)


def authorize(
    request: Request, auth: HTTPAuthorizationCredentials | None, staff: bool = False
) -> Access:
    state = request.app.state
    value = auth.credentials if auth else ""
    customer = identify(state.tokens, value)
    reviewer = identify(state.staff, value)
    if not customer and not reviewer:
        raise HTTPException(
            401,
            "A valid demo token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    principal = reviewer if staff else customer
    if not principal or (customer and reviewer):
        raise HTTPException(403, "Role not permitted.")
    pool = state.reviewer if staff else state.writer
    if pool is None:
        raise HTTPException(503, "Support storage unavailable.")
    return Access(pool, principal)


def customer(
    request: Request,
    auth: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
) -> Access:
    return authorize(request, auth)


def staff(
    request: Request,
    auth: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
) -> Access:
    return authorize(request, auth, True)


Customer = Annotated[Access, Depends(customer)]
Reviewer = Annotated[Access, Depends(staff)]


@router.post("/conversations")
def create_conversation(user: Customer, key: Key) -> Conversation:
    with user.begin() as conn:
        hashed = digest(key)
        lock(conn, "conversation:" + user.principal + hashed)
        row = (
            conn.execute(
                sa.select(conversations).where(conversations.c.request_key == hashed)
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            row = (
                conn.execute(
                    conversations.insert()
                    .values(
                        id=identifier("CON"),
                        customer_id=user.principal,
                        request_key=hashed,
                    )
                    .returning(conversations)
                )
                .mappings()
                .one()
            )
        return Conversation(
            id=row["id"],
            created_at=row["created_at"],
            updated_at=row["created_at"],
            status="active",
        )


@router.get("/conversations")
def list_conversations(user: Customer, offset: Offset = 0) -> list[Conversation]:
    with user.begin() as conn:
        last = (
            sa.select(sa.func.max(turns.c.created_at))
            .where(turns.c.conversation_id == conversations.c.id)
            .scalar_subquery()
        )
        updated = sa.func.coalesce(last, conversations.c.created_at).label("updated_at")
        pending = (
            sa.select(cases.c.refund_id)
            .select_from(cases.join(refund_requests))
            .where(
                cases.c.conversation_id == conversations.c.id,
                refund_requests.c.status == "pending",
            )
            .exists()
        )
        status = sa.case((pending, "waiting_review"), else_="active").label("status")
        rows = conn.execute(
            sa.select(conversations.c.id, conversations.c.created_at, updated, status)
            .order_by(updated.desc(), conversations.c.id)
            .limit(50)
            .offset(offset)
        )
        return [Conversation.model_validate(r) for r in rows.mappings()]


@router.get(
    "/conversations/{conversation_id}/messages", response_model_exclude_none=True
)
def messages(
    user: Customer, conversation_id: Identifier, offset: Offset = 0
) -> list[Turn]:
    with user.begin() as conn:
        require_conversation(conn, conversation_id)
        rows = conn.execute(
            sa.select(turns)
            .where(turns.c.conversation_id == conversation_id)
            .order_by(turns.c.id)
            .limit(50)
            .offset(offset)
        )
        return [Turn.model_validate(r) for r in rows.mappings()]


@router.post("/refund-requests")
def submit_refund(user: Customer, body: Submission, key: Key) -> Case:
    """Submit a confirmed whole-order review. Replays return the original receipt."""
    with user.begin() as conn:
        return reviews.submit(conn, user.principal, body, key)


@router.get("/refund-requests/{refund_id}")
def refund(user: Customer, refund_id: Identifier) -> Case:
    with user.begin() as conn:
        return reviews.get_case(conn, refund_id)


@router.get("/tickets")
def all_tickets(user: Customer, offset: Offset = 0) -> list[Ticket]:
    with user.begin() as conn:
        return reviews.ticket_list(conn, None, offset)


@router.get("/tickets/{ticket_id}")
def ticket(user: Customer, ticket_id: Identifier) -> Ticket:
    with user.begin() as conn:
        matches = reviews.ticket_list(conn, ticket_id)
        if not matches:
            raise HTTPException(404, "Ticket unavailable.")
        return matches[0]


@router.get("/staff/approvals")
def queue(user: Reviewer, offset: Offset = 0) -> list[Case]:
    with user.begin() as conn:
        rows = conn.execute(
            reviews.CASES.where(refund_requests.c.status == "pending")
            .order_by(refund_requests.c.requested_at, refund_requests.c.id)
            .limit(50)
            .offset(offset)
        )
        return [Case.model_validate(r) for r in rows.mappings()]


@router.get("/staff/approvals/{refund_id}")
def evidence(user: Reviewer, refund_id: Identifier) -> Review:
    with user.begin() as conn:
        return reviews.inspect_case(conn, refund_id)


@router.post("/staff/approvals/{refund_id}/decision")
def decision(user: Reviewer, refund_id: Identifier, body: Decision, key: Key) -> Case:
    """Record one simulated decision. No transfer is possible."""
    with user.begin() as conn:
        return reviews.resolve(conn, refund_id, body, key)


@router.get("/staff/tickets/{ticket_id}/audit")
def events(user: Reviewer, ticket_id: Identifier) -> list[Event]:
    with user.begin() as conn:
        return reviews.history(conn, ticket_id)
