from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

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
        if len(value.encode("utf-8")) > 600:
            raise ValueError("Message exceeds 600 UTF-8 bytes")
        return value


class Classification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: Intent


class ChatResponse(Classification):
    reply: str


class Health(BaseModel):
    status: str = "ok"


class Error(BaseModel):
    detail: str


REPLIES: dict[Intent, str] = {
    "tracking": "I can't check shipments yet. Use the tracking link in your dispatch email if you have one.",
    "refund": "I can't check eligibility or submit a refund yet. No refund has been issued here.",
    "billing": "Please contact the store's support team about the charge. Never share card details in chat.",
    "product": "I don't have access to the product catalog yet. Please check the item's listing.",
    "policy": "I can't verify store policies yet. Please check the store's published terms.",
    "unclear": "Could you tell me whether you need help with an order, a product, a payment or a return?",
    "unsupported": "I can help with questions about online shopping and store support.",
    "restricted": "I can't share private records or bypass approval requirements.",
}
