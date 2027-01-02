import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.json_schema import SkipJsonSchema

from .refunds import WINDOW
from .tools import Result, ToolName

Intent = Literal[
    "tracking",
    "refund",
    "billing",
    "product",
    "policy",
    "unclear",
    "unsupported",
    "restricted",
]


def synthetic_only(value: str) -> str:
    if re.search(
        r"(?i)[0-9a-f]{64}|(?:\d[ -]?){13,19}|\bbearer\s+\S+|\b(?:password|pin|cvv)\s*[:=]\s*\S+",
        value,
    ):
        raise ValueError("Use only synthetic examples without credentials.")
    return value


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(
        min_length=1,
        max_length=500,
        json_schema_extra={"example": "Where is order ORD-1042?"},
    )

    @field_validator("message")
    @classmethod
    def limit_bytes(cls, value: str) -> str:
        # Leave room for instructions and the answer within the 1024-token context.
        if "\x00" in value or len(value.encode("utf-8")) > 600:
            raise ValueError("Message exceeds 600 UTF-8 bytes")
        return value


class Classification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: Intent


class SessionChat(ChatRequest):
    @field_validator("message")
    @classmethod
    def prevent_secrets(cls, value: str) -> str:
        return synthetic_only(value)

    conversation_id: str | SkipJsonSchema[None] = Field(
        default=None, pattern=r"^CON-[0-9a-f]{26}$"
    )


class Citation(BaseModel):
    passage_id: str
    document: str
    heading: str
    version: int


class Lookup(BaseModel):
    tool: ToolName
    result: Result | SkipJsonSchema[None] = None


class WorkflowEvent(BaseModel):
    node: Literal[
        "supervisor", "knowledge", "orders", "billing", "classifier", "verify", "resume"
    ]
    outcome: Literal[
        "planned",
        "ok",
        "unavailable",
        "partial",
        "restricted",
        "clarify",
        "abstain",
        "missing",
    ]


class ChatResponse(Classification):
    reply: str
    # Missing fields are omitted on the wire. Swagger UI 4 expects OpenAPI 3.0.
    tool: ToolName | SkipJsonSchema[None] = None
    result: Result | SkipJsonSchema[None] = None
    citations: list[Citation] | SkipJsonSchema[None] = None
    lookups: list[Lookup] | SkipJsonSchema[None] = None
    events: list[WorkflowEvent] | SkipJsonSchema[None] = None
    review_required: bool | SkipJsonSchema[None] = None
    evidence_action: Literal["answer", "abstain", "clarify"] | SkipJsonSchema[None] = (
        None
    )


class Health(BaseModel):
    status: str = "ok"


class Error(BaseModel):
    detail: str


REPLIES: dict[Intent, str] = {
    "tracking": "Please include the demo order reference (such as ORD-1042) to check its status.",
    "refund": f"Request a refund within {WINDOW.days} days of delivery. A captured payment and human approval are required. Include the demo order reference to check eligibility.",
    "billing": "Please include the demo order reference to check payment status. Never share card details.",
    "product": "Please include a demo product code (such as SKU-002) to check price and availability.",
    "policy": "I can't verify store policies yet. Please check the store's published terms.",
    "unclear": "Could you tell me whether you need help with an order, a product, a payment or a return?",
    "unsupported": "I can help with questions about online shopping and store support.",
    "restricted": "I can't share private records or bypass approval requirements.",
}
