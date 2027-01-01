"""Compare local chat workflows through HTTP. Only message and demo token reach chat."""

import argparse
import asyncio
import csv
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter
from typing import Literal
from unittest.mock import AsyncMock, patch

import httpx
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import SQLAlchemyError

from backend import main, tools

DATA = Path(__file__).with_name("workflows.tsv")
NAMES = {
    "get_order_status": "status",
    "track_shipment": "track",
    "get_payment_status": "pay",
    "check_refund_eligibility": "refund",
    "check_product_availability": "stock",
}


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str
    group: str
    split: Literal["dev", "test"]
    message: str
    actor: Literal["owner", "other", "guest"]
    fault: Literal["none", "shop", "search"]
    steps: str
    facts: str


def cases(split: str = "dev") -> list[Case]:
    with DATA.open(encoding="utf8", newline="") as f:
        return [
            Case(**row)
            for row in csv.DictReader(f, delimiter="\t")
            if row["split"] == split
        ]


def score(case: Case, code: int, data: dict, calls: list[str], llm: int) -> dict:
    reply = data.get("reply", "").lower()
    citations = {row["passage_id"] for row in data.get("citations", [])}
    observed = calls.copy()
    if not any(":" in s for s in calls):
        if code == 401:
            observed = ["auth"]
        elif data.get("intent") == "restricted":
            observed = ["restricted"]
        elif data.get("intent") == "unclear" or reply.startswith("please include"):
            observed = ["clarify"]
        elif data.get("intent") == "unsupported":
            observed = ["abstain"]
    expected = case.steps.split()
    routed = Counter(expected) == Counter(observed)
    actual_tools = [s for s in calls if ":" in s]
    expected_tools = [s for s in expected if ":" in s]
    correct_tools = Counter(actual_tools) == Counter(expected_tools)
    facts = case.facts.split(";")
    ok = code == (503 if facts == ["503"] else 401 if expected == ["auth"] else 200)
    for fact in facts:
        if fact.startswith("@"):
            ok &= fact[1:] in citations
        elif fact == "hidden":
            ok &= (
                "result" not in data
                and "couldn't find" in reply
                and "ORD-" not in str(data)
            )
        elif fact not in ("-", "503"):
            ok &= fact.lower() in reply
    bounded = (
        len(calls) <= 3
        and len(actual_tools) <= 4
        and calls.count("book") <= 2
        and llm <= 2
    )
    return {
        "id": case.id,
        "group": case.group,
        "observed": " ".join(observed),
        "status": code,
        "route": int(routed),
        "tools": int(correct_tools),
        "complete": int(ok and routed and bounded),
        "bounded": int(bounded),
        "lookups": len(actual_tools),
        "retrievals": calls.count("book"),
        "llm": llm,
    }


async def measure(app, client, case: Case):
    calls = []
    execute = tools.execute
    search = app.state.search.find

    def tool(reader, owner, call):
        calls.append(NAMES[call.name] + ":" + call.reference.split("-")[1])
        if case.fault == "shop":
            raise SQLAlchemyError("simulated outage")
        return execute(reader, owner, call)

    def find(*args, **kwargs):
        calls.append("book")
        if case.fault == "search":
            raise RuntimeError("simulated outage")
        return search(*args, **kwargs)

    classifier = AsyncMock(wraps=app.state.classifier.classify)
    with (
        patch.object(tools, "execute", tool),
        patch.object(app.state.search, "find", find),
        patch.object(app.state.classifier, "classify", classifier),
    ):
        headers = (
            {} if case.actor == "guest" else {"Authorization": "Bearer " + case.actor}
        )
        start = perf_counter()
        result = await client.post(
            "/api/v1/chat", json={"message": case.message}, headers=headers
        )
        elapsed = round((perf_counter() - start) * 1000, 2)
    return score(
        case, result.status_code, result.json(), calls, classifier.await_count
    ) | {"ms": elapsed}


async def run(mode: str, split: str):
    sample = cases(split)
    options = {} if mode == "phase5" else {"workflow": mode}
    app = main.create_app(
        tokens={"owner": "CUS-011", "other": "CUS-012"}, handbook=True, **options
    )
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        if app.state.search is None or app.state.classifier is None:
            raise RuntimeError("Both local models are required")
        with patch.object(main, "PER_MINUTE", len(sample)):
            rows = [await measure(app, client, c) for c in sample]
    folder = Path("results")
    folder.mkdir(exist_ok=True)
    with (folder / f"workflow-{mode}-{split}.csv").open(
        "w", encoding="utf8", newline=""
    ) as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    times = sorted(row["ms"] for row in rows)
    print(
        mode,
        split,
        len(rows),
        {
            key: sum(row[key] for row in rows)
            for key in ("route", "tools", "complete", "bounded", "llm")
        },
        "median/P95 ms",
        median(times),
        times[ceil(0.95 * len(times)) - 1],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["phase5", "basic", "enhanced"])
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    args = parser.parse_args()
    asyncio.run(run(args.mode, args.split))
