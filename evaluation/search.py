"""Run retrieval on the development split unless explicitly asked for the frozen test."""

import argparse
import json
from math import ceil
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from backend.db.connection import engine
from backend.knowledge.embed import Encoder
from backend.knowledge.search import Search

from .retrieval import Split, cases


def metrics(ids: list[str], required: tuple[str, ...]) -> tuple[float, float, int]:
    ranked = list(dict.fromkeys(ids))[:5]
    hits = [n for n, key in enumerate(ranked, 1) if key in required]
    return len(hits) / len(required), 1 / hits[0] if hits else 0, int(1 in hits)


def run(split: Split):
    sample = cases(split)
    search = Search(engine("reader"), Encoder())
    results = Path("results")
    results.mkdir(exist_ok=True)
    for method in ("bm25", "vector", "hybrid"):
        records = []
        scores = []
        times = []
        for case in sample:
            start = perf_counter()
            hits = search.find(case.question, method)
            elapsed = (perf_counter() - start) * 1000
            times.append(elapsed)
            ids = [h.section.id for h in hits]
            if case.passages:
                scores.append(metrics(ids, case.passages))
            records.append(
                {
                    "id": case.id,
                    "ms": elapsed,
                    "ranked": ids,
                    "cosine": [round(h.cosine, 4) for h in hits],
                    "bm25": [round(h.lexical, 3) for h in hits],
                }
            )
        print(
            split,
            method,
            len(scores),
            [round(mean(v), 4) for v in zip(*scores)],
            "median/P95 ms",
            round(median(times), 2),
            round(sorted(times)[ceil(0.95 * len(times)) - 1], 2),
        )
        (results / f"{method}-{split}.json").write_text(
            json.dumps(records, indent=2), encoding="utf-8"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    run(parser.parse_args().split)
