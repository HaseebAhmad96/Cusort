"""Data checks only. No retrieval, model calls or database access."""

import hashlib
import re
from collections import Counter

import pytest
from pydantic import ValidationError

from backend.db.seed import CATALOG
from backend.refunds import WINDOW
from backend.schemas import ChatRequest
from evaluation.retrieval import DATA, ROOT, Case, cases

BOOK = ROOT / "knowledge"
CATEGORIES = {
    "account-security": "account",
    "faq": "faq",
    "payments": "payments",
    "products": "products",
    "returns-refunds": "refunds",
    "shipping": "shipping",
    "troubleshooting": "troubleshooting",
    "warranty": "warranty",
}


def sections():
    """Check the Markdown contract and build the citation index for validation."""
    paths = sorted(BOOK.glob("*.md"))
    assert {p.stem for p in paths} == CATEGORIES.keys()
    index = {}
    for path in paths:
        header, *blocks = path.read_text(encoding="utf-8").split("\n## ")
        assert re.fullmatch(
            rf"# [^\n]+\n\nCategory: {CATEGORIES[path.stem]}\nVersion: 1\n", header
        )
        assert blocks
        for block in blocks:
            title, body = block.split("\n\n", 1)
            assert re.fullmatch(r"[A-Za-z0-9-]+( [A-Za-z0-9-]+)*", title)
            key = path.stem + "#" + title.lower().replace(" ", "-")
            assert key not in index
            assert body.strip()
            assert not re.search(r"\b(?:ORD|PAY|CUS|SHP|TKT|REF)-\d+", body)
            index[key] = (title, body)
    return index


def test_handbook_matches_shop():
    index = sections()
    products = [title for k, (title, _) in index.items() if k.startswith("products#")]
    expected = [f"SKU-{i:03} {name}" for i, (name, _) in enumerate(CATALOG, 1)]
    assert products == expected
    for key, (title, _) in index.items():
        if key.startswith("troubleshooting#"):
            assert any(title.startswith(name + " ") for name in products)
    assert (
        f"{WINDOW.days} days from confirmed delivery"
        in index["returns-refunds#return-window"][1]
    )


def test_frozen_inputs():
    assert hashlib.sha256(DATA.read_bytes()).hexdigest() == (
        "98cdb8c7baf679e16d73b99462e72308fca7e4752a1d5626412f6134a9e1d095"
    )
    content = b"".join(
        p.name.encode() + b"\0" + p.read_bytes() + b"\0"
        for p in sorted(BOOK.glob("*.md"))
    )
    assert hashlib.sha256(content).hexdigest() == (
        "096c7acc1863e9899116685cae6f5b8ed70052349a9fd713aec739b5583c661b"
    )


def test_retrieval_split_and_citations():
    dev, test = cases(), cases("test")
    sample = dev + test
    assert (len(dev), len(test)) == (40, 20)
    assert {c.id for c in sample} == {f"R{i:03}" for i in range(1, 61)}
    assert len({c.question.casefold() for c in sample}) == 60
    assert Counter(c.category for c in sample) == {
        "refunds": 10,
        "shipping": 8,
        "payments": 8,
        "products": 8,
        "troubleshooting": 8,
        "warranty": 6,
        "account_faq": 6,
        "unknown": 6,
    }
    assert sum(len(c.passages) == 2 for c in sample) == 7
    dev_ids = {p for c in dev for p in c.passages}
    test_ids = {p for c in test for p in c.passages}
    assert dev_ids.isdisjoint(test_ids)
    assert dev_ids | test_ids <= sections().keys()
    for group, n in ((dev, 2), (test, 1)):
        assert Counter(c.action for c in group) == {
            "answer": 18 * n,
            "abstain": n,
            "clarify": n,
        }
    for case in sample:
        ChatRequest(message=case.question)
        assert (case.category == "unknown") == (case.action != "answer")


@pytest.mark.parametrize(
    ("action", "passages"),
    [("answer", ()), ("answer", ("a", "a")), ("clarify", ("a",)), ("abstain", ("a",))],
)
def test_invalid_labels(action, passages):
    with pytest.raises(ValidationError):
        Case.model_validate(
            {**cases()[0].model_dump(), "action": action, "passages": passages}
        )
