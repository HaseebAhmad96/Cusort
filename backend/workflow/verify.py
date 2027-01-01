"""Validate outputs against their sources before assembling a reply."""

import re

from backend import tools
from backend.knowledge.search import Search
from backend.schemas import ChatResponse, Lookup, WorkflowEvent

from .plan import Question, Task

TYPES = {
    "get_order_status": tools.OrderStatus,
    "track_shipment": tools.Shipment,
    "check_product_availability": tools.Product,
    "check_refund_eligibility": tools.Eligibility,
    "get_payment_status": tools.Payment,
}


def verify(task: Task, reply: ChatResponse, search: Search | None) -> None:
    if isinstance(task, tools.ToolCall):
        result = reply.result
        if reply.tool != task.name:
            raise ValueError("Unexpected operation")
        if result is None:
            return
        key = result.sku if isinstance(result, tools.Product) else result.order_id
        if (
            not isinstance(result, TYPES[task.name])
            or key != task.reference
            or reply.reply != result.reply()
        ):
            raise ValueError("Unexpected shop result")
    elif isinstance(task, Question):
        if reply.evidence_action in ("abstain", "clarify") and not reply.citations:
            return
        if not search or not reply.citations or reply.evidence_action != "answer":
            raise ValueError("Missing evidence")
        excerpts = []
        for n, c in enumerate(reply.citations, 1):
            source = search.index.get(c.passage_id)
            if not source or (source.document, source.heading, source.version) != (
                c.document,
                c.heading,
                c.version,
            ):
                raise ValueError("Unknown source")
            excerpts.append(f"[{n}] {source.heading} — {source.body}")
        if reply.reply != "\n\n".join(excerpts):
            raise ValueError("Unsupported text")


def review(result: tools.Result | None) -> bool:
    if isinstance(result, tools.Eligibility):
        return result.decision in {
            "eligible_for_review",
            "manual_review",
            "disputed",
            "pending",
            "expired",
        }
    return isinstance(result, tools.Payment) and "disputed" in result.statuses


def combine(parts: list[ChatResponse], events: list[WorkflowEvent]) -> ChatResponse:
    first = parts[0]
    updates = {"events": events}
    if any(review(p.result) for p in parts):
        updates["review_required"] = True
    if len(parts) == 1:
        return first.model_copy(update=updates)
    lookups = []
    citations = []
    paragraphs = []
    for part in parts:
        if part.tool:
            lookups.append(Lookup(tool=part.tool, result=part.result))
        text = part.reply
        if part.citations:
            offset = len(citations)
            text = re.sub(
                r"^\[(\d+)\]",
                lambda m, offset=offset: f"[{offset + int(m[1])}]",
                text,
                flags=re.MULTILINE,
            )
            citations.extend(part.citations)
        paragraphs.append(text)
    return ChatResponse(
        intent=first.intent,
        reply="\n\n".join(paragraphs),
        lookups=lookups or None,
        citations=citations or None,
        **updates,
    )
