"""Profile the 45 public passages only. Windows peak includes Python and imports."""

import os
import subprocess
from math import ceil
from statistics import median
from time import perf_counter

import numpy as np

from backend.knowledge.embed import Encoder
from backend.knowledge.store import corpus


def main():
    rows = list(corpus().values())
    start = perf_counter()
    model = Encoder()
    print(f"Load {perf_counter() - start:.3f}s")
    samples = []
    for row in rows:
        start = perf_counter()
        vector = model.encode(row.text)
        samples.append((perf_counter() - start) * 1000)
        if len(vector) != 384 or not np.isclose(np.linalg.norm(vector), 1):
            raise ValueError("Expected a normalized MiniLM vector")
    print("Max tokens", max(len(model.tokenizer.encode(s.text).ids) for s in rows))
    print(
        f"{len(rows)} passages, median {median(samples):.2f} ms, P95 {sorted(samples)[ceil(0.95 * len(samples)) - 1]:.2f} ms"
    )
    if os.name == "nt":
        peak = subprocess.check_output(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                f"(Get-Process -Id {os.getpid()}).PeakWorkingSet64",
            ]
        )
        print(f"Peak working set {int(peak) / 2**20:.1f} MiB")


if __name__ == "__main__":
    main()
