import asyncio
import json
from contextlib import asynccontextmanager
from typing import get_args
from unittest.mock import AsyncMock

import httpx
import pytest

from backend import main, provider
from backend.provider import InvalidPrediction, LocalClassifier, Unavailable
from backend.schemas import REPLIES, Classification, Intent

CHAT = "/api/v1/chat"
MESSAGE = {"message": " Where is my order? "}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@asynccontextmanager
async def api_client(app):
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        yield client


@pytest.fixture
def model():
    stub = AsyncMock()
    stub.classify.return_value = Classification(intent="tracking")
    return stub


@pytest.mark.anyio
async def test_chat_and_docs(model):
    async with api_client(main.create_app(model)) as client:
        assert (await client.get("/health")).json() == {"status": "ok"}
        assert CHAT in (await client.get("/openapi.json")).json()["paths"]
        docs = (await client.get("/docs")).text
        assert "/swagger/swagger-ui-bundle.js" in docs and "cdn." not in docs
        assert (await client.get("/swagger/swagger-ui.css")).is_success
        result = await client.post(CHAT, json=MESSAGE)
        assert result.json() == {"intent": "tracking", "reply": REPLIES["tracking"]}
        model.classify.assert_awaited_once_with("Where is my order?")
        assert set(REPLIES) == set(get_args(Intent))


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"message": " "},
        {"message": 1},
        {"message": "x" * 501},
        {"message": "日" * 201},
        {"message": "secret", "role": "staff"},
    ],
)
@pytest.mark.anyio
async def test_validation_does_not_echo_input(model, body):
    async with api_client(main.create_app(model)) as client:
        response = await client.post(CHAT, json=body)
        assert response.status_code == 422
        assert "secret" not in response.text
        model.classify.assert_not_awaited()


@pytest.mark.parametrize(
    ("error", "code"),
    [(InvalidPrediction, 502), (Unavailable, 503), (TimeoutError, 504)],
)
@pytest.mark.anyio
async def test_failure_is_redacted_and_not_retried(model, error, code):
    model.classify.side_effect = error("private details")
    async with api_client(main.create_app(model)) as client:
        response = await client.post(CHAT, json=MESSAGE)
        assert response.status_code == code and "private" not in response.text
        model.classify.assert_awaited_once()


@pytest.mark.anyio
async def test_missing_model_keeps_liveness(monkeypatch, tmp_path):
    monkeypatch.setattr(provider, "MODEL", tmp_path / "missing")
    async with api_client(main.create_app()) as client:
        assert (await client.get("/health")).status_code == 200
        assert (await client.post(CHAT, json=MESSAGE)).status_code == 503


@pytest.mark.anyio
async def test_timeout_releases_slot(model, monkeypatch):
    async def slow(message):
        await asyncio.sleep(1)

    monkeypatch.setattr(main, "TIMEOUT", 0.02)
    model.classify.side_effect = slow
    async with api_client(main.create_app(model)) as client:
        assert (await client.post(CHAT, json=MESSAGE)).status_code == 504
        model.classify.side_effect = None
        assert (await client.post(CHAT, json=MESSAGE)).status_code == 200


@pytest.mark.anyio
async def test_rate_limit(model):
    async with api_client(main.create_app(model)) as client:
        for _ in range(main.PER_MINUTE):
            assert (await client.post(CHAT, json=MESSAGE)).status_code == 200
        blocked = await client.post(CHAT, json=MESSAGE)
        assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) > 0
        assert model.classify.await_count == main.PER_MINUTE
        assert (await client.get("/health")).status_code == 200


def test_concurrent_calls_do_not_queue(model):
    async def run():
        entered, release = asyncio.Event(), asyncio.Event()

        async def hold(message):
            entered.set()
            await release.wait()
            return Classification(intent="tracking")

        model.classify.side_effect = hold
        app = main.create_app(model)
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            first = asyncio.create_task(client.post(CHAT, json=MESSAGE))
            await asyncio.wait_for(entered.wait(), 1)
            try:
                result = await asyncio.wait_for(client.post(CHAT, json=MESSAGE), 1)
                assert result.status_code == 429
            finally:
                release.set()
                await first

    asyncio.run(run())


@pytest.mark.anyio
async def test_public_evidence_and_outage(model, monkeypatch):
    from unittest.mock import Mock

    from backend.knowledge.search import Hit
    from backend.knowledge.store import corpus

    search = Mock()
    search.index = corpus()
    section = corpus()["returns-refunds#return-window"]
    search.find.return_value = [Hit(section, 0, 0.82)]
    monkeypatch.setattr(main, "Encoder", Mock())
    monkeypatch.setattr(main, "Search", Mock(return_value=search))
    app = main.create_app(model, reader=Mock(), tokens={}, handbook=True)
    async with api_client(app) as client:
        ask = {"message": "What is the return window?"}
        result = (await client.post(CHAT, json=ask)).json()
        assert result["citations"][0]["version"] == 1
        assert result["reply"].endswith(section.body)
        assert "tool" not in result
        search.find.side_effect = RuntimeError("secret")
        failed = await client.post(CHAT, json=ask)
        assert failed.status_code == 503 and "secret" not in failed.text
        assert (
            await client.post(CHAT, json={"message": "Refund ORD-1042"})
        ).status_code == 401
        assert (await client.get("/health")).is_success
        model.classify.assert_not_awaited()
        assert search.find.call_count == 2


@pytest.mark.parametrize(
    ("finish", "content"),
    [
        ("length", '{"intent":"refund"}'),
        ("stop", "no"),
        ("stop", '{"intent":"approve"}'),
        ("stop", '{"intent":"tracking","reply":"sent"}'),
    ],
)
def test_model_contract(finish, content):
    def handler(request):
        payload = json.loads(request.content)
        assert payload["max_tokens"] == 32
        assert payload["messages"][-1] == {"role": "user", "content": "synthetic"}
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": finish, "message": {"content": content}}]
            },
        )

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), base_url="http://test"
        ) as client:
            with pytest.raises(InvalidPrediction):
                await LocalClassifier(client).classify("synthetic")

    asyncio.run(run())
