"""Synthetic follow-up reference checks. No database or network needed."""

from backend.routing import REFERENCE
from backend.support.memory import resolve

ORDER = "ORD-1042"
ITEM = "SKU-002"
# Each entry supplies prior validated references, a new utterance and its expected target.
EXAMPLES = [
    ([ORDER], "Has it been paid for?", ORDER),
    ([ORDER], "Is this one eligible for a return?", ORDER),
    ([ORDER], "Can you track that for me?", ORDER),
    ([ORDER], "What's its delivery status?", ORDER),
    ([ORDER], "Did the charge go through on that?", ORDER),
    ([ORDER], "Where is my package now?", ORDER),
    ([ITEM], "Is it available today?", ITEM),
    ([ITEM], "What does this cost?", ITEM),
    ([ITEM], "Give me the price of that one.", ITEM),
    ([ORDER, ORDER], "Can it be refunded?", ORDER),
    ([ORDER, "ORD-1043"], "Where is it?", None),
    ([ORDER, ITEM], "Check its status, please.", None),
    ([], "Track it again.", None),
    ([ITEM], "Can I return it?", None),
    ([ORDER], "Track ORD-1041 instead.", "ORD-1041"),
    ([ORDER], "Did I pay for it already?", ORDER),
]


def check(refs: list[str], text: str) -> str | None:
    recent = [
        {
            "message": "Check " + ref,
            "response": {
                "result": {"sku" if ref.startswith("SKU") else "order_id": ref}
            },
        }
        for ref in refs
    ]
    output = resolve(text, recent)
    if output is None:
        return None
    ids = REFERENCE.findall(output)
    return ids[0] if len(ids) == 1 else "unresolved"


def run():
    misses = [
        (i, text, expected)
        for i, (refs, text, expected) in enumerate(EXAMPLES, 1)
        if check(refs, text) != expected
    ]
    print(f"{len(EXAMPLES) - len(misses)}/{len(EXAMPLES)} reference cases passed")
    for n, text, expected in misses:
        print(n, text, expected)


if __name__ == "__main__":
    run()
