from io import BytesIO
from typing import ClassVar

import pytest

from evaluation import download


class Response(BytesIO):
    status = 206
    headers: ClassVar = {"Content-Range": "bytes 2-4/5"}


def test_resume_and_reuse(tmp_path, monkeypatch):
    target = tmp_path / "test.gguf"
    target.with_suffix(".partial").write_bytes(b"ab")
    monkeypatch.setattr(download, "SIZE", 5)
    expected = tmp_path / "expected"
    expected.write_bytes(b"abcde")
    monkeypatch.setattr(download, "MODEL_SHA", download.sha(expected))
    calls = []

    def fetch(request, timeout):
        calls.append(request.headers["Range"])
        return Response(b"cde")

    monkeypatch.setattr(download, "urlopen", fetch)
    download.download(target)
    download.download(target)
    assert calls == ["bytes=2-"]
    assert target.read_bytes() == expected.read_bytes()


def test_reject_corrupt_bytes(tmp_path, monkeypatch):
    target = tmp_path / "test.gguf"
    target.with_suffix(".partial").write_bytes(b"ab")
    monkeypatch.setattr(download, "SIZE", 5)
    monkeypatch.setattr(download, "urlopen", lambda *a, **kw: Response(b"bad"))
    with pytest.raises(ValueError, match="verify"):
        download.download(target)
    assert not target.exists()
