"""Exact retrieval over a small, reviewed, public corpus."""

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Literal

import sqlalchemy as sa

from .embed import Encoder
from .store import Section, corpus, sections

Method = Literal["bm25", "vector", "hybrid"]
STOP = {
    "a",
    "an",
    "the",
    "and",
    "or",
    "of",
    "to",
    "for",
    "from",
    "by",
    "on",
    "in",
    "is",
    "it",
    "be",
    "has",
    "have",
    "can",
    "do",
    "does",
    "i",
    "me",
    "my",
    "you",
    "your",
    "how",
    "what",
    "which",
    "with",
    "that",
    "this",
    "if",
    "at",
    "are",
    "was",
    "will",
    "would",
    "should",
}


def terms(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.casefold()) if w not in STOP]


@dataclass(frozen=True)
class Hit:
    section: Section
    lexical: float
    cosine: float


def bm25(query: str, rows: list[Section]) -> dict[str, float]:
    """Okapi BM25 with positive IDF, k1=1.5, b=0.75 and unique query terms."""
    docs = {s.id: Counter(terms(s.text)) for s in rows}
    if not docs:
        return {}
    avg = sum(d.total() for d in docs.values()) / len(docs) or 1
    idf = {}
    for term in set(terms(query)):
        freq = sum(term in d for d in docs.values())
        idf[term] = math.log1p((len(rows) - freq + 0.5) / (freq + 0.5))
    scores = {}
    for key, doc in docs.items():
        k = 1.5 * (0.25 + 0.75 * doc.total() / avg)
        scores[key] = math.fsum(
            weight * doc[t] * 2.5 / (doc[t] + k) for t, weight in idf.items()
        )
    return scores


def rank(scores: dict[str, float]) -> list[str]:
    return sorted(scores, key=lambda k: (-scores[k], k))


def fuse(*lists: list[str]) -> list[str]:
    """RRF over at most ten candidates per retriever. Never add zero lexical hits."""
    scores = Counter()
    for ids in lists:
        for position, key in enumerate(ids[:10], 1):
            scores[key] += 1 / (60 + position)
    return rank(scores)


class Search:
    def __init__(self, reader: sa.Engine, encoder: Encoder):
        if reader.url.username != "cusort_reader":
            raise ValueError("Search requires restricted credentials")
        self.reader = reader
        self.encoder = encoder
        self.index = corpus()

    def find(
        self,
        query: str,
        method: Method = "vector",
        *,
        category: str | None = None,
        sku: str | None = None,
    ) -> list[Hit]:
        if method not in ("bm25", "vector", "hybrid"):
            raise ValueError("Unknown retriever")
        cols = [c for c in sections.c if c.name != "embedding"]
        if method != "bm25":
            embedding = self.encoder.encode(query)
            cols.append(
                sections.c.embedding.cosine_distance(embedding).label("distance")
            )
        stmt = sa.select(*cols)
        expected = self.index
        for name, value in (("category", category), ("sku", sku)):
            if value is not None:
                stmt = stmt.where(sections.c[name] == value)
                expected = {
                    k: s for k, s in expected.items() if getattr(s, name) == value
                }
        cosine = {}
        found = {}
        with self.reader.connect() as conn:
            for row in conn.execute(stmt).mappings():
                fields = dict(row)
                if method != "bm25":
                    similarity = 1 - fields.pop("distance")
                    if not math.isfinite(similarity):
                        raise ValueError("Invalid similarity")
                    cosine[row.id] = similarity
                found[row.id] = Section.model_validate(fields)
        # Reject stale, missing or tampered records before returning any text.
        if found != expected:
            raise ValueError("Handbook out of sync")
        scores = bm25(query, list(found.values())) if method != "vector" else {}
        lexical = [k for k in rank(scores) if scores[k] > 0]
        semantic = rank(cosine)
        order = (
            fuse(lexical, semantic)
            if method == "hybrid"
            else lexical
            if method == "bm25"
            else semantic
        )
        return [Hit(found[k], scores.get(k, 0), cosine.get(k, 0)) for k in order[:5]]
