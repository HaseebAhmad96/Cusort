"""Separate public evidence from customer records and shop seeding."""

import re
from pathlib import Path

import sqlalchemy as sa
from pgvector.sqlalchemy import VECTOR
from pydantic import BaseModel, ConfigDict, PositiveInt

from .artifacts import REVISION

ROOT = Path(__file__).resolve().parents[2] / "knowledge"
handbook = sa.MetaData()
sections = sa.Table(
    "handbook_sections",
    handbook,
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


class Section(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    id: str
    document: str
    category: str
    version: PositiveInt
    sku: str | None
    heading: str
    body: str
    revision: str = REVISION

    @property
    def text(self) -> str:
        return f"{self.document}. {self.heading}. {self.body}"


def parse(path: Path) -> list[Section]:
    header, *blocks = path.read_text(encoding="utf-8").split("\n## ")
    match = re.fullmatch(
        r"# ([^\n]+)\n\nCategory: ([a-z-]+)\nVersion: ([1-9][0-9]*)\n", header
    )
    if not match or not blocks or not re.fullmatch("[a-z-]+", path.stem):
        raise ValueError(f"Malformed handbook file {path.name}")
    title, category, version = match.groups()
    result = []
    for block in blocks:
        heading, _, body = block.partition("\n\n")
        if (
            not re.fullmatch(r"[A-Za-z0-9-]+( [A-Za-z0-9-]+)*", heading)
            or not body.strip()
        ):
            raise ValueError(f"Invalid section in {path.name}")
        sku = re.match(r"SKU-[0-9]{3}\b", heading)
        result.append(
            Section(
                id=path.stem + "#" + heading.lower().replace(" ", "-"),
                document=title,
                category=category,
                version=int(version),
                sku=sku.group() if sku else None,
                heading=heading,
                body=body.strip(),
            )
        )
    return result


def corpus(root: Path = ROOT) -> dict[str, Section]:
    rows = [s for path in sorted(root.glob("*.md")) for s in parse(path)]
    index = {s.id: s for s in rows}
    if not index or len(index) != len(rows):
        raise ValueError("Empty handbook or duplicate ID")
    return index
