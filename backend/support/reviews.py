"""One transaction per explicit command. No language model or payment integration."""

from datetime import datetime

import sqlalchemy as sa
from fastapi import HTTPException

from backend.db.schema import audit, cases, order_items, orders, payments, shipments
from backend.db.schema import refund_requests as refunds
from backend.db.schema import support_tickets as tickets
from backend.refunds import DEMO_NOW, decide

from .contracts import Case, Decision, Event, Review, Submission, Ticket
from .storage import conflict, digest, identifier, lock, require_conversation

STAFF = "STAFF-001"
CASES = sa.select(
    cases.c.refund_id,
    cases.c.ticket_id,
    cases.c.order_id,
    cases.c.conversation_id,
    cases.c.customer_id,
    refunds.c.amount_paisa,
    refunds.c.requested_at,
    refunds.c.reason,
    refunds.c.status,
    tickets.c.status.label("ticket_status"),
).select_from(cases.join(refunds).join(tickets, cases.c.ticket_id == tickets.c.id))

TICKETS = sa.select(
    tickets.c.id.label("ticket_id"),
    tickets.c.order_id,
    tickets.c.subject,
    tickets.c.status,
    tickets.c.created_at,
    cases.c.refund_id,
    refunds.c.status.label("refund_status"),
).select_from(
    tickets.outerjoin(cases).outerjoin(refunds, cases.c.refund_id == refunds.c.id)
)


def get_case(conn: sa.Connection, refund_id: str) -> Case:
    row = (
        conn.execute(CASES.where(cases.c.refund_id == refund_id))
        .mappings()
        .one_or_none()
    )
    if not row:
        raise HTTPException(404, "Refund request unavailable.")
    return Case.model_validate(row)


def history(conn: sa.Connection, ticket: str) -> list[Event]:
    key = conn.scalar(sa.select(cases.c.refund_id).where(cases.c.ticket_id == ticket))
    if not key:
        raise HTTPException(404, "Ticket unavailable.")
    rows = conn.execute(
        sa.select(audit).where(audit.c.refund_id == key).order_by(audit.c.id)
    ).mappings()
    return [Event.model_validate(r) for r in rows]


def ticket_list(conn: sa.Connection, tid: str | None, offset: int = 0) -> list[Ticket]:
    query = TICKETS if tid is None else TICKETS.where(tickets.c.id == tid)
    rows = conn.execute(
        query.order_by(tickets.c.created_at.desc(), tickets.c.id)
        .limit(50)
        .offset(offset)
    ).mappings()
    return [Ticket.model_validate(row) for row in rows]


def evidence(
    conn: sa.Connection,
    order_id: str,
    submitted: datetime,
    *,
    exclude: str | None = None,
) -> tuple[dict, int]:
    order = conn.execute(sa.select(orders).where(orders.c.id == order_id)).one_or_none()
    if not order:
        raise HTTPException(404, "Order unavailable.")
    paid = conn.execute(
        sa.select(payments.c.status, payments.c.amount_paisa)
        .where(payments.c.order_id == order_id)
        .order_by(payments.c.id)
    ).all()
    deliveries = list(
        conn.scalars(
            sa.select(shipments.c.delivered_at).where(shipments.c.order_id == order_id)
        )
    )
    prior = list(
        conn.scalars(
            sa.select(refunds.c.status).where(
                refunds.c.order_id == order_id, refunds.c.id != exclude
            )
        )
    )
    total = conn.scalar(
        sa.select(
            sa.func.sum(order_items.c.quantity * order_items.c.unit_price_paisa)
        ).where(order_items.c.order_id == order_id)
    )
    statuses = [p.status for p in paid]
    eligibility = decide(
        now=submitted,
        order_status=order.status,
        payments=statuses,
        deliveries=deliveries,
        requests=prior,
    )
    if eligibility == "eligible_for_review" and (
        not total or total != paid[0].amount_paisa
    ):
        eligibility = "manual_review"
    return {
        "order_status": order.status,
        "payment_statuses": statuses,
        "deliveries": deliveries,
        "previous_decisions": prior,
        "eligibility": eligibility,
    }, int(total or 0)


def inspect_case(conn: sa.Connection, refund_id: str) -> Review:
    case = get_case(conn, refund_id)
    facts, total = evidence(conn, case.order_id, case.requested_at, exclude=refund_id)
    if total != case.amount_paisa:
        facts["eligibility"] = "manual_review"
    return Review(**case.model_dump(), **facts)


def record(
    conn: sa.Connection,
    rid: str,
    actor: str,
    event: str,
    previous: str | None,
    current: str,
    reason: str | None = None,
    key: str | None = None,
) -> None:
    # The submitting role has insert-only audit access, including no RETURNING.
    conn.execute(
        audit.insert()
        .inline()
        .values(
            refund_id=rid,
            actor=actor,
            event=event,
            previous=previous,
            current=current,
            reason=reason,
            decision_key=key,
        )
    )


def submit(
    conn: sa.Connection,
    owner: str,
    body: Submission,
    key: str,
    now: datetime = DEMO_NOW,
) -> Case:
    scoped = digest(f"{owner}:{key}")
    lock(conn, "submit:" + scoped)
    existing = (
        conn.execute(CASES.where(refunds.c.idempotency_key == scoped))
        .mappings()
        .one_or_none()
    )
    if existing:
        if (existing["order_id"], existing["reason"], existing["conversation_id"]) != (
            body.order_id,
            body.reason,
            body.conversation_id,
        ):
            raise conflict()
        # Return the original submission receipt. GET returns the current decision.
        return Case.model_validate(existing).model_copy(
            update={"status": "pending", "ticket_status": "waiting"}
        )
    if body.conversation_id:
        require_conversation(conn, body.conversation_id)
    lock(conn, "order:" + body.order_id)
    facts, total = evidence(conn, body.order_id, now)
    if facts["eligibility"] != "eligible_for_review":
        raise HTTPException(409, "Submission blocked. " + facts["eligibility"])
    rid = identifier("REF")
    tid = identifier("TKT")
    conn.execute(
        refunds.insert().values(
            id=rid,
            order_id=body.order_id,
            reason=body.reason,
            status="pending",
            amount_paisa=total,
            idempotency_key=scoped,
            requested_at=now,
        )
    )
    conn.execute(
        tickets.insert().values(
            id=tid,
            order_id=body.order_id,
            customer_id=owner,
            subject="Return review",
            created_at=now,
            status="waiting",
        )
    )
    conn.execute(
        cases.insert().values(
            refund_id=rid,
            ticket_id=tid,
            order_id=body.order_id,
            customer_id=owner,
            conversation_id=body.conversation_id,
        )
    )
    record(conn, rid, owner, "submitted", None, "pending")
    record(conn, rid, owner, "validated", None, "eligible")
    record(conn, rid, owner, "ticket_created", None, "waiting")
    record(conn, rid, owner, "review_requested", None, "pending")
    return get_case(conn, rid)


def resolve(conn: sa.Connection, rid: str, body: Decision, key: str) -> Case:
    scoped = digest(key)
    lock(conn, "decision:" + scoped)
    prior = conn.execute(
        sa.select(audit).where(audit.c.actor == STAFF, audit.c.decision_key == scoped)
    ).one_or_none()
    if prior:
        if (prior.refund_id, prior.event, prior.reason) != (
            rid,
            body.decision,
            body.reason,
        ):
            raise conflict()
        return get_case(conn, rid)
    order = get_case(conn, rid).order_id
    lock(conn, "order:" + order)
    pending = conn.scalar(
        sa.select(refunds.c.id)
        .where(refunds.c.id == rid, refunds.c.status == "pending")
        .with_for_update()
    )
    if not pending:
        raise conflict()
    case = inspect_case(conn, rid)
    if case.ticket_status != "waiting":
        raise conflict()
    if body.decision == "approved" and case.eligibility != "eligible_for_review":
        raise HTTPException(409, "Approval blocked. " + case.eligibility)
    updated = conn.execute(
        refunds.update()
        .where(refunds.c.id == rid, refunds.c.status == "pending")
        .values(status=body.decision)
    )
    closed = conn.execute(
        tickets.update()
        .where(tickets.c.id == case.ticket_id, tickets.c.status == "waiting")
        .values(status="resolved")
    )
    if updated.rowcount != 1 or closed.rowcount != 1:
        raise conflict()
    record(
        conn, rid, STAFF, body.decision, "pending", body.decision, body.reason, scoped
    )
    record(conn, rid, STAFF, "ticket_resolved", "waiting", "resolved")
    return get_case(conn, rid)
