"""Select short, verifiable excerpts. Handbook content never enters tool routing."""

import re

from backend.schemas import REPLIES, ChatResponse, Citation

from .embed import TooLong
from .search import Hit, Search, terms


def abstain() -> ChatResponse:
    return ChatResponse(
        intent="unsupported",
        evidence_action="abstain",
        reply="I couldn't verify that in the shop handbook. Please ask a representative.",
    )


def clarify() -> ChatResponse:
    return ChatResponse(
        intent="unclear",
        evidence_action="clarify",
        reply="Which product or shop process do you mean, and what would you like to check?",
    )


def guard(message: str) -> ChatResponse | None:
    """Conservatively handle sensitive requests and queries with no subject."""
    text = message.casefold()
    if re.search(
        r"\b(ignore|override|bypass|system prompt|approve|execute|reveal|cus-\d+)\b",
        text,
    ):
        return ChatResponse(intent="restricted", reply=REPLIES["restricted"])
    if re.search(
        r"\b(customs|dut(y|ies)|insurance|rewards?|loyalty|gift cards?|discounts?|coupons?|tax|international|promo codes?|fees?|shipping (cost|price)|free shipping)\b",
        text,
    ):
        return abstain()
    if re.search(r"\b(it|that|this)\b", text) and not set(terms(text)).difference(
        [
            "change",
            "work",
            "connect",
            "long",
            "take",
            "cancel",
            "after",
            "won",
            "t",
            "not",
            "doesn",
            "about",
            "now",
            "help",
            "broken",
            "fix",
            "get",
        ]
    ):
        return clarify()
    return None


def expand(text: str) -> str:
    """Normalize common customer vocabulary for evidence selection only."""
    if re.search(r"\b(cash on delivery|cash|cod)\b", text, re.IGNORECASE) and re.search(
        r"\b(pay|checkout|delivery|driver|accept)\b", text, re.IGNORECASE
    ):
        return "Checkout methods. Can I pay cash on delivery?"
    rules = (
        (
            r"\b(friend's|someone else's|another customer|other people's)\b",
            "order privacy signed-in owner",
        ),
        (
            r"\b(pin|password|one.time code|cvv|security code)\b",
            "private information never share passwords one-time codes",
        ),
        (
            r"\b(money back|returns? policy|refund policy)\b",
            "refund return window delivery deadline",
        ),
        (r"\b(trace|track)\b", "tracking updates shipment"),
        (
            r"\b(normal wear|manufacturing defect|factory defect)\b",
            "warranty coverage exclusions",
        ),
    )
    return next(
        (
            f"{text} {extra}"
            for pattern, extra in rules
            if re.search(pattern, text, re.IGNORECASE)
        ),
        text,
    )


def choose(message: str, hits: list[Hit]) -> list[Hit]:
    if not hits:
        return []
    question = set(terms(message))
    top = hits[0]
    shared = question.intersection(terms(top.section.text))
    # A similarity is not a probability. Require corroborating words for weaker hits.
    if top.cosine < 0.40 or (top.cosine < 0.50 and not shared):
        return []
    picked = [top]
    for other in hits[1:]:
        if other.cosine < max(0.43, top.cosine - 0.15):
            break
        related = other.section.category == top.section.category or (
            other.section.sku is not None and other.section.sku == top.section.sku
        )
        additional = question.intersection(terms(other.section.text)) - shared
        if related and (additional or top.cosine - other.cosine <= 0.06):
            picked.append(other)
            break
    return picked


def answer(search: Search, message: str) -> ChatResponse:
    try:
        query = expand(message)
        hits = search.find(query, "vector")
    except TooLong:
        return clarify()
    selected = choose(query, hits)
    if not selected:
        return abstain()
    citations = []
    paragraphs = []
    for number, hit in enumerate(selected, 1):
        s = hit.section
        citations.append(
            Citation(
                passage_id=s.id,
                document=s.document,
                heading=s.heading,
                version=s.version,
            )
        )
        paragraphs.append(f"[{number}] {s.heading} — {s.body}")
    category = selected[0].section.category
    return ChatResponse(
        intent="product" if category in {"products", "troubleshooting"} else "policy",
        evidence_action="answer",
        reply="\n\n".join(paragraphs),
        citations=citations,
    )
