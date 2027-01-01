"""Exercise the real chat route in-process. No provider calls or credentials."""

import argparse
import asyncio
import csv
import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

from backend import main
from backend.knowledge.store import corpus

from .retrieval import Split, cases


async def run(split: Split):
    sample = cases(split)
    index = corpus()
    provider = AsyncMock()
    app = main.create_app(provider, handbook=True, tokens={}, workflow="phase5")
    results = Path("results")
    results.mkdir(exist_ok=True)
    records = []
    replies = []
    # Override only the per-minute transport budget for sequential offline evaluation.
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        with patch.object(main, "PER_MINUTE", len(sample)):
            for case in sample:
                response = await client.post(
                    "/api/v1/chat", json={"message": case.question}
                )
                response.raise_for_status()
                data = response.json()
                replies.append(data)
                action = data.get("evidence_action", data["intent"])
                citations = data.get("citations", [])
                ids = [c["passage_id"] for c in citations]
                if action == "answer":
                    if not ids or len(ids) != len(set(ids)):
                        raise ValueError("Missing or duplicate citation")
                    excerpts = []
                    for i, c in enumerate(citations, 1):
                        s = index[c["passage_id"]]
                        if (s.document, s.heading, s.version) != (
                            c["document"],
                            c["heading"],
                            c["version"],
                        ):
                            raise ValueError("Invalid citation metadata")
                        excerpts.append(f"[{i}] {s.heading} — {s.body}")
                    if data["reply"] != "\n\n".join(excerpts):
                        raise ValueError("Unverified excerpt")
                elif ids:
                    raise ValueError("Unexpected citations")
                full = case.action == action and set(case.passages) <= set(ids)
                records.append([case.id, action, " ".join(ids), int(full)])
    provider.classify.assert_not_awaited()
    (results / f"answers-{split}.json").write_text(
        json.dumps(replies, indent=2), encoding="utf-8"
    )
    with (results / f"answers-{split}.csv").open(
        "w", newline="", encoding="utf-8"
    ) as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["id", "action", "citations", "covers_required_evidence"])
        writer.writerows(records)
    print(
        "Action and evidence coverage", sum(r[-1] for r in records), "/", len(records)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    asyncio.run(run(parser.parse_args().split))
