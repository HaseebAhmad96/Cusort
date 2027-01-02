from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from backend.schemas import ChatResponse, synthetic_only
from backend.tools import OrderId

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9-]{1,32}$")]


class StrictBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=200)

    @field_validator("reason")
    @classmethod
    def printable(cls, value: str) -> str:
        if not value.isprintable():
            raise ValueError("Use plain text")
        return synthetic_only(value)


class Submission(StrictBody):
    order_id: OrderId
    conversation_id: Identifier | None = None
    confirmed: StrictBool

    @field_validator("confirmed")
    @classmethod
    def explicit(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Explicit confirmation required")
        return value


class Decision(StrictBody):
    decision: Literal["approved", "rejected"]


class Conversation(BaseModel):
    id: str
    created_at: datetime
    updated_at: datetime
    status: Literal["active", "waiting_review"]


class Turn(BaseModel):
    id: int
    message: str
    response: ChatResponse
    created_at: datetime


class Ticket(BaseModel):
    ticket_id: str
    order_id: str | None
    status: str
    subject: str
    created_at: datetime
    refund_id: str | None
    refund_status: str | None


class Case(BaseModel):
    refund_id: str
    ticket_id: str
    order_id: str
    amount_paisa: int
    requested_at: datetime
    reason: str
    status: Literal["pending", "approved", "rejected"]
    ticket_status: Literal["waiting", "resolved"]


class Review(Case):
    payment_statuses: list[str]
    deliveries: list[datetime | None]
    order_status: str
    eligibility: str
    previous_decisions: list[str]
    policy: str = "Captured payment, whole order, confirmed delivery within 30 days at submission, human approval required."


class Event(BaseModel):
    actor: str
    event: str
    previous: str | None
    current: str
    reason: str | None
    created_at: datetime
