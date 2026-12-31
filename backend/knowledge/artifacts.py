"""Explicit setup only. Never fetch a model from the chat path."""

import hashlib
from pathlib import Path
from urllib.request import urlopen

REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
BASE = (
    f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{REVISION}"
)
DIRECTORY = Path(".models/minilm")
FILES = {
    "tokenizer.json": (
        466247,
        "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    ),
    "onnx/model.onnx": (
        90405214,
        "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
    ),
}


def verify(path: Path, size: int, digest: str) -> None:
    with path.open("rb") as stream:
        if (
            path.stat().st_size != size
            or hashlib.file_digest(stream, "sha256").hexdigest() != digest
        ):
            raise ValueError(f"Invalid MiniLM artifact: {path.name}")


def prepare(*, download: bool = False) -> None:
    for name, (size, digest) in FILES.items():
        path = DIRECTORY / Path(name).name
        if download and not path.exists():
            DIRECTORY.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(".part")
            with (
                urlopen(f"{BASE}/{name}", timeout=90) as response,
                temp.open("wb") as out,
            ):
                while chunk := response.read(1024 * 256):
                    if out.tell() + len(chunk) > size:
                        raise ValueError("Unexpected artifact size")
                    out.write(chunk)
            verify(temp, size, digest)
            temp.replace(path)
        verify(path, size, digest)


if __name__ == "__main__":
    prepare(download=True)
    print("Verified local MiniLM model and tokenizer.")
