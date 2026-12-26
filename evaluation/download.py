"""Fetch the pinned public GGUF with bounded retries and resumable transfers."""

import shutil
import time
from pathlib import Path
from urllib.request import Request, urlopen

from evaluation.baseline import MODEL_SHA, sha

URL = "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf"
SIZE = 491400032


def download(target: Path, attempts: int = 3) -> None:
    target.parent.mkdir(exist_ok=True, parents=True)
    if target.exists():
        if sha(target) == MODEL_SHA:
            return
        raise ValueError(
            f"Existing {target} has an unexpected checksum. Inspect it first."
        )
    partial = target.with_suffix(".partial")
    for attempt in range(attempts):
        offset = partial.stat().st_size if partial.exists() else 0
        if offset >= SIZE:
            break
        request = Request(URL, headers={"Range": f"bytes={offset}-"})
        try:
            with urlopen(request, timeout=90) as response:
                if response.status == 206:
                    if (
                        response.headers.get("Content-Range")
                        != f"bytes {offset}-{SIZE - 1}/{SIZE}"
                    ):
                        raise ValueError("Unexpected byte range")
                elif response.status != 200 or offset:
                    raise ValueError("Server did not honor the requested range")
                with partial.open("ab") as output:
                    shutil.copyfileobj(response, output)
        except OSError:
            if attempt + 1 == attempts:
                raise
            time.sleep(2**attempt)
    if partial.stat().st_size != SIZE or sha(partial) != MODEL_SHA:
        raise ValueError(f"Could not verify {partial}. Do not load this file.")
    partial.rename(target)


if __name__ == "__main__":
    download(Path(".models/qwen.gguf"))
    print("Verified local Qwen model.")
