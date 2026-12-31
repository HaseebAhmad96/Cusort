"""Validate the frozen retrieval benchmark independently of any search engine."""

import csv
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evaluation" / "retrieval.tsv"
Split = Literal["dev", "test"]


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    id: str = Field(pattern=r"^R[0-9]{3}$")
    split: Split
    category: str = Field(min_length=1)
    question: str = Field(min_length=1, max_length=500)
    action: Literal["answer", "abstain", "clarify"]
    passages: tuple[str, ...]
    expected: str = Field(min_length=1)

    @model_validator(mode="after")
    def evidence(self) -> "Case":
        if (self.action == "answer") != bool(self.passages):
            raise ValueError("Only answerable cases require passages")
        if len(set(self.passages)) != len(self.passages):
            raise ValueError("Repeated passage")
        return self


def cases(split: Split = "dev") -> list[Case]:
    """Only the evaluator should see the labels. Give search just case.question."""
    if split not in ("dev", "test"):
        raise ValueError("Unknown split")
    with DATA.open(encoding="utf-8", newline="") as stream:
        rows = csv.DictReader(stream, delimiter="\t", strict=True)
        return [
            Case.model_validate({**row, "passages": row["passages"].split()})
            for row in rows
            if row["split"] == split
        ]


if __name__ == "__main__":
    for split in ("dev", "test"):
        sample = cases(split)
        counts = Counter(case.action for case in sample)
        evidence = {p for case in sample for p in case.passages}
        print(
            f"{split}: {len(sample)} questions, {dict(counts)}, {len(evidence)} target sections"
        )
