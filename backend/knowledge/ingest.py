"""Atomically synchronize the reviewed local handbook. Never called by chat."""

from time import perf_counter

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from backend.db.connection import engine

from .embed import Encoder
from .store import Section, corpus, sections


def sync(
    conn: sa.Connection, index: dict[str, Section], encoder: Encoder
) -> tuple[int, int]:
    if not index or any(key != value.id for key, value in index.items()):
        raise ValueError("Invalid handbook")
    conn.execute(sa.text("SELECT pg_advisory_xact_lock(314160)"))
    cols = [c for c in sections.c if c.name != "embedding"]
    old = {row.id: dict(row) for row in conn.execute(sa.select(*cols)).mappings()}
    changed = []
    for item in index.values():
        fields = item.model_dump()
        if fields != old.get(item.id):
            changed.append(dict(fields, embedding=encoder.encode(item.text)))
    if changed:
        stmt = insert(sections)
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=["id"],
                set_={
                    c.name: stmt.excluded[c.name] for c in sections.c if c.name != "id"
                },
            ),
            changed,
        )
    stale = old.keys() - index.keys()
    if stale:
        conn.execute(sections.delete().where(sections.c.id.in_(sorted(stale))))
    return len(changed), len(stale)


if __name__ == "__main__":
    start = perf_counter()
    encoder = Encoder()
    loaded = perf_counter()
    data = corpus()
    with engine("admin").begin() as conn:
        changed, removed = sync(conn, data, encoder)
    print(
        f"Model load {loaded - start:.3f}s. Sync {perf_counter() - loaded:.3f}s. "
        f"{len(data)} passages, {changed} updated, {removed} removed."
    )
