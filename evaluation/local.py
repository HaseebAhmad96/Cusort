"""Run one private, short-lived llama.cpp process on the loopback interface."""

import json
import secrets
import socket
import subprocess
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path

RUNTIME = "llama.cpp b13721"
BINARY = Path(".models/llama/llama-server.exe").resolve()


class LocalModel:
    def __init__(self, port: int, key: str):
        self.port = port
        self.key = key

    def request(self, path: str, payload: dict | None = None) -> dict:
        connection = HTTPConnection("127.0.0.1", self.port, timeout=90)
        try:
            body = json.dumps(payload) if payload is not None else None
            connection.request(
                "POST" if body else "GET",
                path,
                body,
                {
                    "Authorization": f"Bearer {self.key}",
                    "Content-Type": "application/json",
                },
            )
            response = connection.getresponse()
            if response.status != 200:
                raise RuntimeError(
                    f"Local model returned HTTP {response.status}: {response.read(500)!r}"
                )
            return json.loads(response.read())
        finally:
            connection.close()

    def create_chat_completion(self, **options) -> dict:
        return self.request("/v1/chat/completions", {"seed": 42, **options})


@contextmanager
def local_model(path: Path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    client = LocalModel(port, secrets.token_hex(24))
    args = [
        str(BINARY),
        "-m",
        str(path.resolve()),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--api-key",
        client.key,
        "--no-webui",
        "-t",
        "4",
        "-tb",
        "4",
        "-ngl",
        "0",
        "-c",
        "1024",
        "-np",
        "1",
    ]
    process = subprocess.Popen(
        args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        for _ in range(120):
            if process.poll() is not None:
                raise RuntimeError(f"Local model exited with code {process.returncode}")
            try:
                if client.request("/health").get("status") == "ok":
                    break
            except (OSError, RuntimeError):
                pass
            time.sleep(0.25)
        else:
            raise TimeoutError("Local model did not become ready")
        yield client
    finally:
        process.terminate()
        process.wait(timeout=10)
