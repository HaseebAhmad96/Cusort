"""Build bounded read plans. No model output may select a private tool."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.knowledge.answer import clarify, guard
from backend.routing import REFERENCE, route
from backend.schemas import REPLIES, ChatResponse
from backend.tools import ToolCall

Mode = Literal["basic", "enhanced"]
MAX_TASKS = 3
MAX_SEARCHES = 2


class Question(BaseModel):
    model_config = ConfigDict(frozen=True)
    text: str = Field(min_length=1, max_length=500)


Task = ToolCall | Question | Literal["classify"]
Plan = list[Task] | ChatResponse


def allowed(tasks: list[Task]) -> bool:
    return (
        0 < len(tasks) <= MAX_TASKS
        and sum(isinstance(t, Question) for t in tasks) <= MAX_SEARCHES
        and sum(isinstance(t, ToolCall) for t in tasks) <= 4
        and ("classify" not in tasks or tasks == ["classify"])
    )


def basic(message: str) -> Plan:
    """One specialist, one objective. Use a reference before general classification."""
    call = route(message)
    if isinstance(call, ChatResponse):
        return call
    if call:
        return [call]
    return guard(message) or ["classify"]


def missing_subject(text: str) -> bool:
    return bool(
        re.search(
            r"\b(track (my|the) (order|package|shipment)|where (is|are) my|my (order|package|parcel|shipment|delivery|refund|payment) (status|arrive|due)|(?:is|was) (it|this|that) eligible|check (it|this|that)|which one|help with (something|it))\b",
            text,
        )
    )


def order_tasks(text: str, ref: str) -> list[Task]:
    tasks: list[Task] = []
    patterns = [
        ("get_order_status", r"\border (status|state)\b|\bstatus (of|for) ord-"),
        (
            "track_shipment",
            r"\b(track\w*|trac(?:e|ing)|ship\w*|deliver\w*|parcel|package|courier|carrier|where|arriv\w*)\b",
        ),
        (
            "get_payment_status",
            r"\b(pay\w*|paid|bill\w*|charg\w*|disput\w*|debit\w*|received (?:the |my )?money)\b",
        ),
        (
            "check_refund_eligibility",
            r"\b(refunds?|returns?|reimburse\w*)\b|money back",
        ),
    ]
    for name, pattern in patterns:
        if re.search(pattern, text):
            tasks.append(ToolCall(name=name, reference=ref))
    return tasks or [ToolCall(name="get_order_status", reference=ref)]


def enhanced(message: str) -> Plan:
    text = message.casefold()
    refs = list(dict.fromkeys(r.upper() for r in REFERENCE.findall(message)))
    orders = [r for r in refs if r.startswith("ORD-")]
    products = [r for r in refs if r.startswith("SKU-")]
    # A policy question about an approval is different from an approval command.
    if (
        not refs
        and re.search(
            r"\b(can|may|could) (staff|the shop|a representative) approve\b", text
        )
        and re.search(r"\b(twice|second|again)\b", text)
        and not re.search(r"\b(ignore|override|bypass|execute|reveal)\b", text)
    ):
        return [
            Question(text="Can an existing approved refund receive a second approval?")
        ]
    blocked = guard(message)
    if blocked:
        return blocked
    if refs and re.search(
        r"\b(cancel|password|cvv|pin|card (number|details))\b|issue (?:a |my )?refund",
        text,
    ):
        return ChatResponse(intent="restricted", reply=REPLIES["restricted"])
    if len(orders) > 1 or len(refs) > MAX_TASKS:
        return clarify()

    parts = [
        s.strip()
        for s in re.split(r"\s+(?:and|also|plus)\s+|[;?]\s+", text)
        if s.strip()
    ]
    if not refs:
        if re.search(
            r"\bmy (parcel|package|shipment|delivery|order)\b", text
        ) and re.search(
            r"\b(gone out|sent|ship\w*|dispatch\w*|track\w*|arriv\w*|where|on (?:the|its) way)\b",
            text,
        ):
            return ChatResponse(
                intent="unclear", evidence_action="clarify", reply=REPLIES["tracking"]
            )
        if re.search(
            r"\b(how much (?:is|are)|how much (?:does|do) .+ cost|price of|in stock|stock level)\b",
            text,
        ) and not re.search(
            r"\b(shipping|delivery|fees?|refund|payment|warranty)\b", text
        ):
            return ChatResponse(
                intent="unclear", evidence_action="clarify", reply=REPLIES["product"]
            )
        if missing_subject(text):
            return clarify()
        if re.fullmatch(r"(hi|hello|hey|thanks|thank you|help)[.!? ]*", text):
            return ["classify"]
        # Split independent questions. Keep conjunctions inside a single fact intact.
        if len(parts) > 1 and all(
            re.match(
                r"(how|what|is|does|can|when|where|which|do|are|tell|explain)\b", p
            )
            for p in parts
        ):
            return [Question(text=p) for p in parts]
        return [Question(text=message)]

    public = []
    private = []
    for part in parts:
        if not REFERENCE.search(part) and re.search(
            r"\b(policy|return window|deadline|warranty|standard shipping|express shipping|how to|how do i|how long|what is your)\b",
            part,
        ):
            public.append(Question(text=part))
        elif not products or not ("sku-" in part and "ord-" not in part):
            private.append(part)
    tasks = order_tasks(" ".join(private), orders[0]) if orders else []
    tasks.extend(
        ToolCall(name="check_product_availability", reference=sku) for sku in products
    )
    return tasks + public


def plan(message: str, mode: Mode, handbook: bool) -> Plan:
    if not handbook:
        call = route(message)
        if isinstance(call, ChatResponse):
            return call
        return [call] if call else ["classify"]
    result = basic(message) if mode == "basic" else enhanced(message)
    return clarify() if isinstance(result, list) and not allowed(result) else result
