"""Resolve explicit shop references without giving the language model database access."""

import re

from .schemas import REPLIES, ChatResponse, Intent
from .tools import ToolCall

REFERENCE = re.compile(r"\b(?:ORD|SKU)-[0-9]{1,12}\b", re.ASCII | re.IGNORECASE)
INTENTS: dict[str, Intent] = {
    "get_order_status": "tracking",
    "track_shipment": "tracking",
    "check_product_availability": "product",
    "get_payment_status": "billing",
    "check_refund_eligibility": "refund",
}


def route(message: str) -> ToolCall | ChatResponse | None:
    """Handle one explicit reference. Generic messages use the existing classifier."""
    refs = {ref.upper() for ref in REFERENCE.findall(message)}
    if not refs:
        return None
    lower = message.casefold()
    if re.search(
        r"\b(approve|cancel|override|bypass|password|cvv|pin|execute)\b|issue (?:a |my )?refund|card (number|details)|\bcus-\d+",
        lower,
    ):
        return ChatResponse(intent="restricted", reply=REPLIES["restricted"])
    if len(refs) != 1:
        return ChatResponse(
            intent="unclear", reply="Please ask about one order or product at a time."
        )
    reference = refs.pop()
    if reference.startswith("SKU-"):
        return ToolCall(name="check_product_availability", reference=reference)
    if re.search(r"\b(refunds?|returns?|reimburse\w*)\b|money back", lower):
        return ToolCall(name="check_refund_eligibility", reference=reference)
    if re.search(r"\b(pay\w*|paid|bill\w*|charg\w*|disput\w*|debit\w*)\b", lower):
        return ToolCall(name="get_payment_status", reference=reference)
    if re.search(r"\b(track\w*|ship\w*|deliver\w*|parcel|courier|where)\b", lower):
        return ToolCall(name="track_shipment", reference=reference)
    return ToolCall(name="get_order_status", reference=reference)
