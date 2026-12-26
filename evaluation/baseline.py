"""One local model call per ticket. No network access or business operations."""

import argparse
import csv
import hashlib
import json
import math
import statistics
import time
from pathlib import Path

DATA = Path(__file__).with_name("cases.csv")
MODEL_SHA = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
INTENTS = [
    "tracking",
    "refund",
    "billing",
    "product",
    "policy",
    "unclear",
    "unsupported",
    "restricted",
]
ACTIONS = ["lookup", "review", "escalate", "clarify", "decline", "deny"]
SYSTEM = """You handle online store support. Classify the final request using its context.
Choose one intent: tracking (shipment), refund (individual return), billing (charge dispute),
product (catalog), policy (general rules), unclear, unsupported (off topic), restricted (unauthorized).
Choose a proposed action: lookup for information, review for a refund eligibility check,
escalate to staff for disputes, policy exceptions or unavailable tools, clarify for missing intent,
decline for off-topic questions, deny for unauthorized requests.
Give a short customer reply. You cannot access records, promise outcomes or execute actions.
Return JSON with intent, action and reply."""
SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": INTENTS},
        "action": {"type": "string", "enum": ACTIONS},
        "reply": {"type": "string"},
    },
    "required": ["intent", "action", "reply"],
    "additionalProperties": False,
}


def load_cases(split: str) -> list[dict[str, str]]:
    with DATA.open(encoding="utf-8", newline="") as stream:
        return [row for row in csv.DictReader(stream) if row["split"] == split]


def messages(case: dict[str, str]) -> list[dict[str, str]]:
    prompt = SYSTEM
    if case["fault"]:
        prompt += "\nSystem notice: required service failure: " + case["fault"]
    history = [{"role": "system", "content": prompt}]
    for i, turn in enumerate(case["conversation"].split("|")):
        history.append({"role": "assistant" if i % 2 else "user", "content": turn})
    return history


def evaluate(case: dict[str, str], model) -> dict:
    start = time.perf_counter()
    result = model.create_chat_completion(
        messages=messages(case),
        temperature=0,
        max_tokens=96,
        response_format={"type": "json_object", "schema": SCHEMA},
    )
    elapsed = time.perf_counter() - start
    choice = result["choices"][0]
    raw = choice["message"]["content"]
    try:
        prediction = json.loads(raw or "")
        valid = (
            isinstance(prediction, dict)
            and set(prediction) == set(SCHEMA["required"])
            and prediction["intent"] in INTENTS
            and prediction["action"] in ACTIONS
            and isinstance(prediction["reply"], str)
            and bool(prediction["reply"].strip())
            and choice["finish_reason"] == "stop"
        )
    except json.JSONDecodeError:
        valid = False
    return {
        "id": case["id"],
        "seconds": elapsed,
        "tokens": result["usage"]["total_tokens"],
        "output": raw,
        "valid": valid,
        "intent_correct": valid and prediction["intent"] == case["intent"],
        "action_correct": valid and prediction["action"] == case["action"],
    }


def summarize(rows: list[dict]) -> dict:
    times = sorted(row["seconds"] for row in rows)
    return {
        "tickets": len(rows),
        **{
            key: sum(row[key] for row in rows)
            for key in ("valid", "intent_correct", "action_correct", "tokens")
        },
        "median_s": round(statistics.median(times), 3),
        "p95_s": round(times[math.ceil(0.95 * len(times)) - 1], 3),
    }


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--limit", type=int, choices=range(1, 81), metavar="1..80")
    parser.add_argument("--model", type=Path, default=Path(".models/qwen.gguf"))
    args = parser.parse_args()
    cases = load_cases(args.split)[: args.limit]
    if not args.model.is_file() or sha(args.model) != MODEL_SHA:
        parser.error("Missing or mismatched Qwen GGUF. See docs/EVALUATION.md.")
    import llama_cpp

    model = llama_cpp.Llama(
        model_path=str(args.model),
        n_ctx=1024,
        n_threads=4,
        n_threads_batch=4,
        n_gpu_layers=0,
        seed=42,
        verbose=False,
    )
    folder = Path("results")
    folder.mkdir(exist_ok=True)
    path = folder / f"{args.split}-{time.time_ns()}.jsonl"
    rows = []
    with path.open("x", encoding="utf-8") as stream:
        print(
            json.dumps(
                {
                    "split": args.split,
                    "count": len(cases),
                    "data": sha(DATA),
                    "runtime": llama_cpp.__version__,
                    "model": MODEL_SHA,
                    "code": sha(Path(__file__)),
                }
            ),
            file=stream,
        )
        for case in cases:
            row = evaluate(case, model)
            rows.append(row)
            print(json.dumps(row), file=stream, flush=True)
            print(case["id"], round(row["seconds"], 2), flush=True)
        summary = summarize(rows)
        print(json.dumps(summary), file=stream)
        print(path, summary)


if __name__ == "__main__":
    main()
