"""SQLAlchemy Core metadata. Monetary amounts are integer PKR paisa."""

import sqlalchemy as sa

metadata = sa.MetaData(
    naming_convention={
        "pk": "pk_%(table_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "ix": "ix_%(table_name)s_%(column_0_name)s",
    }
)


def identifier() -> sa.Column:
    return sa.Column("id", sa.String(32), primary_key=True)


def order_ref() -> sa.Column:
    return sa.Column("order_id", sa.ForeignKey("orders.id"), nullable=False, index=True)


def status(*values: str) -> sa.Column:
    # Use portable strings with a database constraint for each status vocabulary.
    return sa.Column(
        "status",
        sa.Enum(*values, name="status", native_enum=False, create_constraint=True),
        nullable=False,
    )


customers = sa.Table(
    "customers",
    metadata,
    identifier(),
    sa.Column("display_name", sa.String(64), nullable=False),
    sa.CheckConstraint("btrim(display_name) <> ''", name="name"),
)

products = sa.Table(
    "products",
    metadata,
    identifier(),
    sa.Column("name", sa.String(120), nullable=False),
    sa.Column("price_paisa", sa.Integer, nullable=False),
    sa.Column("stock", sa.Integer, nullable=False),
    sa.CheckConstraint("price_paisa > 0", name="price"),
    sa.CheckConstraint("stock >= 0", name="stock"),
)

orders = sa.Table(
    "orders",
    metadata,
    identifier(),
    sa.Column("customer_id", sa.ForeignKey("customers.id"), nullable=False, index=True),
    sa.Column("placed_at", sa.DateTime(timezone=True), nullable=False),
    status("processing", "shipped", "delivered", "cancelled"),
    sa.UniqueConstraint("id", "customer_id"),
)

order_items = sa.Table(
    "order_items",
    metadata,
    sa.Column("order_id", sa.ForeignKey("orders.id"), primary_key=True),
    sa.Column("product_id", sa.ForeignKey("products.id"), primary_key=True),
    sa.Column("quantity", sa.Integer, nullable=False),
    sa.Column("unit_price_paisa", sa.Integer, nullable=False),
    sa.CheckConstraint("quantity > 0", name="quantity"),
    sa.CheckConstraint("unit_price_paisa > 0", name="price"),
)

payments = sa.Table(
    "payments",
    metadata,
    identifier(),
    order_ref(),
    sa.Column("amount_paisa", sa.Integer, nullable=False),
    status("pending", "captured", "failed", "disputed"),
    sa.CheckConstraint("amount_paisa > 0", name="amount"),
)

shipments = sa.Table(
    "shipments",
    metadata,
    identifier(),
    order_ref(),
    sa.Column("tracking_code", sa.String(40), nullable=False, unique=True),
    sa.Column("shipped_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("delivered_at", sa.DateTime(timezone=True)),
    status("in_transit", "delayed", "delivered"),
    sa.CheckConstraint(
        "(status = 'delivered') = (delivered_at IS NOT NULL)", name="delivery_status"
    ),
    sa.CheckConstraint("delivered_at >= shipped_at", name="chronology"),
)

refund_requests = sa.Table(
    "refund_requests",
    metadata,
    identifier(),
    order_ref(),
    sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("reason", sa.String(200), nullable=False),
    sa.Column("amount_paisa", sa.Integer, nullable=False),
    sa.Column("idempotency_key", sa.String(80), nullable=False, unique=True),
    status("pending", "approved", "rejected"),
    sa.CheckConstraint("amount_paisa > 0", name="amount"),
)

sa.Index(
    "uq_pending_refund_per_order",
    refund_requests.c.order_id,
    unique=True,
    postgresql_where=refund_requests.c.status == "pending",
)

support_tickets = sa.Table(
    "support_tickets",
    metadata,
    identifier(),
    sa.Column("customer_id", sa.ForeignKey("customers.id"), nullable=False, index=True),
    sa.Column("order_id", sa.String(32)),
    sa.Column("subject", sa.String(160), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    status("open", "waiting", "resolved"),
    sa.ForeignKeyConstraint(
        ["order_id", "customer_id"], ["orders.id", "orders.customer_id"]
    ),
)


# The original eight fixtures are independent of application history.
SHOP_TABLES = tuple(metadata.sorted_tables)
refund_requests.append_constraint(
    sa.UniqueConstraint("id", "order_id", name="uq_refund_order")
)
support_tickets.append_constraint(
    sa.UniqueConstraint("id", "order_id", "customer_id", name="uq_ticket_owner")
)


def recorded_at() -> sa.Column:
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )


conversations = sa.Table(
    "conversations",
    metadata,
    identifier(),
    sa.Column("customer_id", sa.ForeignKey("customers.id"), nullable=False, index=True),
    sa.Column("request_key", sa.String(64)),
    recorded_at(),
    sa.UniqueConstraint("id", "customer_id", name="uq_conversation_owner"),
    sa.UniqueConstraint(
        "customer_id", "request_key", name="uq_customer_conversation_key"
    ),
)

turns = sa.Table(
    "conversation_turns",
    metadata,
    sa.Column("id", sa.BigInteger, primary_key=True),
    sa.Column("conversation_id", sa.String(32), nullable=False, index=True),
    sa.Column("customer_id", sa.String(32), nullable=False),
    sa.Column("message", sa.String(500), nullable=False),
    sa.Column("response", sa.JSON, nullable=False),
    sa.Column("request_key", sa.String(64)),
    recorded_at(),
    sa.UniqueConstraint("conversation_id", "request_key", name="uq_turn_key"),
    sa.ForeignKeyConstraint(
        ["conversation_id", "customer_id"],
        ["conversations.id", "conversations.customer_id"],
    ),
)

cases = sa.Table(
    "refund_cases",
    metadata,
    sa.Column("refund_id", sa.String(32), primary_key=True),
    sa.Column("ticket_id", sa.String(32), nullable=False, unique=True),
    sa.Column("order_id", sa.String(32), nullable=False, index=True),
    sa.Column("customer_id", sa.String(32), nullable=False),
    sa.Column("conversation_id", sa.String(32)),
    sa.ForeignKeyConstraint(
        ["conversation_id", "customer_id"],
        ["conversations.id", "conversations.customer_id"],
    ),
    sa.ForeignKeyConstraint(
        ["refund_id", "order_id"], ["refund_requests.id", "refund_requests.order_id"]
    ),
    sa.ForeignKeyConstraint(
        ["ticket_id", "order_id", "customer_id"],
        [
            "support_tickets.id",
            "support_tickets.order_id",
            "support_tickets.customer_id",
        ],
    ),
)

audit = sa.Table(
    "audit_events",
    metadata,
    sa.Column("id", sa.BigInteger, primary_key=True),
    sa.Column(
        "refund_id", sa.ForeignKey("refund_cases.refund_id"), nullable=False, index=True
    ),
    sa.Column("actor", sa.String(32), nullable=False),
    sa.Column("event", sa.String(32), nullable=False),
    sa.Column("previous", sa.String(16)),
    sa.Column("current", sa.String(16), nullable=False),
    sa.Column("reason", sa.String(200)),
    sa.Column("decision_key", sa.String(64)),
    recorded_at(),
    sa.UniqueConstraint("actor", "decision_key", name="uq_staff_decision_key"),
)
