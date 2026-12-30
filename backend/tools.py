"""Allowlisted, read-only support tools. All private queries run as the scoped reader."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Connection, Engine, select

from .db import schema as db
from .db.connection import customer_read
from .refunds import DEMO_NOW, GUIDANCE, Decision, decide

OrderId = Annotated[str, Field(pattern=r"^ORD-[0-9]{1,12}$")]
Sku = Annotated[str, Field(pattern=r"^SKU-[0-9]{1,12}$")]
ToolName = Literal[
    "get_order_status",
    "track_shipment",
    "check_product_availability",
    "get_payment_status",
    "check_refund_eligibility",
]


class ToolCall(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: ToolName
    reference: OrderId | Sku

    @model_validator(mode="after")
    def validate_reference(self) -> "ToolCall":
        if self.reference.startswith("SKU-") != (
            self.name == "check_product_availability"
        ):
            raise ValueError("Wrong reference type for tool")
        return self


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class OrderStatus(Record):
    order_id: OrderId
    status: Literal["processing", "shipped", "delivered", "cancelled"]

    def reply(self) -> str:
        return f"{self.order_id} is {self.status}."


class Parcel(Record):
    tracking_code: str
    status: Literal["in_transit", "delayed", "delivered"]


class Shipment(Record):
    order_id: OrderId
    parcels: list[Parcel]

    def reply(self) -> str:
        if not self.parcels:
            return f"No shipment is recorded for {self.order_id}."
        details = ", ".join(
            f"{p.tracking_code} ({p.status.replace('_', ' ')})" for p in self.parcels
        )
        return f"Shipment tracking for {self.order_id} shows {details}."


class Product(Record):
    sku: Sku
    name: str
    stock: int = Field(ge=0)
    price_paisa: int = Field(gt=0)

    def reply(self) -> str:
        price, paisa = divmod(self.price_paisa, 100)
        availability = f"{self.stock} in stock" if self.stock else "out of stock"
        return f"{self.name} ({self.sku}) costs PKR {price:,}.{paisa:02}. Currently {availability}."


class Payment(Record):
    order_id: OrderId
    statuses: list[Literal["captured", "failed", "pending", "disputed"]]

    def reply(self) -> str:
        if not self.statuses:
            return f"No payment is recorded for {self.order_id}."
        notice = (
            " A human representative must review the dispute."
            if "disputed" in self.statuses
            else ""
        )
        return (
            f"Payment status for {self.order_id} is {', '.join(self.statuses)}.{notice}"
        )


class Eligibility(Record):
    order_id: OrderId
    decision: Decision
    as_of: datetime

    def reply(self) -> str:
        return f"{self.order_id} (demo date {self.as_of.date()}) - {GUIDANCE[self.decision]}"


Result = OrderStatus | Shipment | Product | Payment | Eligibility


def get_order_status(conn: Connection, order_id: str) -> OrderStatus | None:
    status = conn.scalar(select(db.orders.c.status).where(db.orders.c.id == order_id))
    return OrderStatus(order_id=order_id, status=status) if status else None


def track_shipment(conn: Connection, order: OrderStatus) -> Shipment:
    s = db.shipments.c
    rows = conn.execute(
        select(s.tracking_code, s.status)
        .where(s.order_id == order.order_id)
        .order_by(s.id)
    )
    return Shipment(
        order_id=order.order_id, parcels=[Parcel(**row) for row in rows.mappings()]
    )


def check_product_availability(conn: Connection, sku: str) -> Product | None:
    p = db.products.c
    row = (
        conn.execute(select(p.name, p.stock, p.price_paisa).where(p.id == sku))
        .mappings()
        .one_or_none()
    )
    return Product(sku=sku, **row) if row else None


def get_payment_status(conn: Connection, order: OrderStatus) -> Payment:
    p = db.payments.c
    statuses = conn.scalars(
        select(p.status).where(p.order_id == order.order_id).order_by(p.id)
    )
    return Payment(order_id=order.order_id, statuses=list(statuses))


def check_refund_eligibility(
    conn: Connection, order: OrderStatus, now: datetime
) -> Eligibility:
    s = db.shipments.c
    r = db.refund_requests.c
    decision = decide(
        now=now,
        order_status=order.status,
        payments=get_payment_status(conn, order).statuses,
        deliveries=list(
            conn.scalars(select(s.delivered_at).where(s.order_id == order.order_id))
        ),
        requests=list(
            conn.scalars(select(r.status).where(r.order_id == order.order_id))
        ),
    )
    return Eligibility(order_id=order.order_id, decision=decision, as_of=now)


def execute(reader: Engine, customer: str, call: ToolCall) -> Result | None:
    # See the same snapshot across all reads for a decision.
    scoped = reader.execution_options(isolation_level="REPEATABLE READ")
    with customer_read(scoped, customer) as conn:
        if call.name == "check_product_availability":
            return check_product_availability(conn, call.reference)
        order = get_order_status(conn, call.reference)
        if order is None or call.name == "get_order_status":
            return order
        if call.name == "track_shipment":
            return track_shipment(conn, order)
        if call.name == "get_payment_status":
            return get_payment_status(conn, order)
        if call.name == "check_refund_eligibility":
            return check_refund_eligibility(conn, order, DEMO_NOW)
        raise ValueError("Unknown tool")
