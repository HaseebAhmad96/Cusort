"""Public handbook with local MiniLM embeddings."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import VECTOR

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "handbook_sections",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("document", sa.Text, nullable=False),
        sa.Column("category", sa.Text, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("sku", sa.Text),
        sa.Column("heading", sa.Text, nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("revision", sa.Text, nullable=False),
        sa.Column("embedding", VECTOR(384), nullable=False),
    )
    op.execute("GRANT SELECT ON handbook_sections TO cusort_reader")


def downgrade() -> None:
    # The extension can predate this migration or be shared with other tables.
    op.drop_table("handbook_sections")
