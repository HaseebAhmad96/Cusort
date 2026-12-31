"""Run online migrations against the local database or a supplied test connection."""

from alembic import context

from backend.db.connection import engine
from backend.db.schema import metadata
from backend.knowledge.store import handbook


def migrate(connection):
    context.configure(connection=connection, target_metadata=[metadata, handbook])
    with context.begin_transaction():
        context.run_migrations()


provided = context.config.attributes.get("connection")
if provided is not None:
    migrate(provided)
else:
    with engine("admin").connect() as connection:
        migrate(connection)
