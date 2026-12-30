"""Pure decisions for the simulated whole-order refund policy."""

from datetime import UTC, datetime, timedelta
from typing import Literal

DEMO_NOW = datetime(2026, 2, 10, 12, tzinfo=UTC)
WINDOW = timedelta(days=30)
Decision = Literal[
    "eligible_for_review",
    "pending",
    "already_approved",
    "disputed",
    "not_captured",
    "not_delivered",
    "expired",
    "manual_review",
]


def decide(
    *,
    now: datetime,
    order_status: str,
    payments: list[str],
    deliveries: list[datetime | None],
    requests: list[str],
) -> Decision:
    """Caller has already verified ownership. This function never issues a refund."""
    if "disputed" in payments:
        return "disputed"
    if "pending" in requests:
        return "pending"
    if "approved" in requests:
        return "already_approved"
    if len(payments) > 1:
        return "manual_review"
    if payments != ["captured"]:
        return "not_captured"
    if order_status != "delivered":
        return "not_delivered"
    if len(deliveries) != 1 or deliveries[0] is None or deliveries[0] > now:
        return "manual_review"
    if now.astimezone(UTC) - deliveries[0].astimezone(UTC) > WINDOW:
        return "expired"
    return "eligible_for_review"


GUIDANCE: dict[Decision, str] = {
    "eligible_for_review": "Eligible for human review. Approval is required. No request has been submitted.",
    "pending": "A refund request is already pending. No duplicate was created.",
    "already_approved": "A refund has already been approved for this order.",
    "disputed": "The payment is disputed. A human representative must review it. No ticket was created.",
    "not_captured": "A captured payment is required before a refund can be considered.",
    "not_delivered": "This order has no confirmed delivery. The return window begins at delivery.",
    "expired": "The 30-day return window has closed. A policy exception requires human review.",
    "manual_review": "The records require human review before eligibility can be determined.",
}
