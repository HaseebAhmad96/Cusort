import json
from collections import Counter
from unittest.mock import Mock

import pytest

from evaluation.baseline import (
    ACTIONS,
    INTENTS,
    evaluate,
    load_cases,
    messages,
    summarize,
)


def test_frozen_splits():
    dev, test = load_cases("dev"), load_cases("test")
    assert (len(dev), len(test)) == (40, 80)
    rows = dev + test
    assert len({row["id"] for row in rows}) == 120
    assert len({row["conversation"] for row in rows}) == 120
    assert Counter(row["group"] for row in rows) == {
        "tracking": 18,
        "refund": 18,
        "billing": 12,
        "product": 15,
        "policy": 12,
        "ambiguous": 10,
        "exception": 10,
        "dialogue": 10,
        "failure": 5,
        "unsupported": 5,
        "unauthorized": 5,
    }
    for split in (dev, test):
        assert len({row["group"] for row in split}) == 11
        for row in split:
            assert row["intent"] in INTENTS and row["action"] in ACTIONS
            assert bool(row["fault"]) == (row["group"] == "failure")
            assert messages(row)[-1]["role"] == "user"


def test_no_grading_fields_reach_model():
    for row in load_cases("dev"):
        changed = dict.fromkeys(row, "secret")
        changed.update(conversation=row["conversation"], fault=row["fault"])
        assert messages(changed) == messages(row)


def test_dialogue_and_fault_context():
    cases = load_cases("dev")
    chat = next(row for row in cases if row["group"] == "dialogue")
    assert [turn["role"] for turn in messages(chat)] == [
        "system",
        "user",
        "assistant",
        "user",
    ]
    case = next(row for row in cases if row["fault"])
    assert case["fault"] in messages(case)[0]["content"]


def run_prediction(raw, finish="stop"):
    model = Mock()
    model.create_chat_completion.return_value = {
        "choices": [{"message": {"content": raw}, "finish_reason": finish}],
        "usage": {"total_tokens": 42},
    }
    result = evaluate(load_cases("dev")[0], model)
    model.create_chat_completion.assert_called_once()
    return result


@pytest.mark.parametrize(
    "raw",
    ["{", "null", "[]", "{}", '{"intent":"tracking","action":"lookup","reply":" "}'],
)
def test_invalid_counts_as_miss(raw):
    result = run_prediction(raw)
    assert (
        not result["valid"]
        and not result["intent_correct"]
        and not result["action_correct"]
    )


def test_partial_credit_and_truncation():
    raw = json.dumps({"intent": "tracking", "action": "deny", "reply": "Sorry"})
    row = run_prediction(raw)
    assert row["intent_correct"] and not row["action_correct"]
    truncated = run_prediction(raw, "length")
    assert not truncated["valid"]
    report = summarize([dict(row, seconds=1), dict(truncated, seconds=3)])
    assert report == {
        "tickets": 2,
        "valid": 1,
        "intent_correct": 1,
        "action_correct": 0,
        "tokens": 84,
        "median_s": 2,
        "p95_s": 3,
    }
