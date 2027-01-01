import hashlib
from collections import Counter

from backend.knowledge.store import corpus
from backend.schemas import ChatRequest
from evaluation.workflows import DATA, cases, score


def test_frozen_workflows():
    assert (
        hashlib.sha256(DATA.read_bytes()).hexdigest()
        == "205c8dc3ce8e4cda17f100353e21c7cfc09f3559f35c83dd1366db976ad7f833"
    )
    dev, test = cases(), cases("test")
    assert (len(dev), len(test)) == (40, 20)
    rows = dev + test
    assert len({c.message.casefold() for c in rows}) == len({c.id for c in rows}) == 60
    assert Counter(c.group for c in rows) == {
        "order": 8,
        "product": 8,
        "billing": 8,
        "multi": 12,
        "ambiguous": 6,
        "sensitive": 6,
        "failure": 6,
        "unsupported": 6,
    }
    index = corpus()
    for c in rows:
        assert ChatRequest(message=c.message).model_dump() == {"message": c.message}
        for fact in c.facts.split(";"):
            if fact.startswith("@"):
                assert fact[1:] in index


def test_score_requires_correct_call_and_fact():
    c = cases()[0]
    assert score(c, 200, {"reply": "processing"}, ["status:1043"], 0)["complete"]
    assert not score(c, 200, {"reply": "processing"}, ["status:1044"], 0)["complete"]
    assert not score(c, 200, {"reply": "shipped"}, ["status:1043"], 0)["complete"]
    assert not score(c, 200, {"reply": "processing"}, ["status:1043"], 3)["complete"]
