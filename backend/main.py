import asyncio
import math
import time
from collections import deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from swagger_ui_bundle import swagger_ui_path

from .provider import Classifier, InvalidPrediction, Unavailable, local_classifier
from .schemas import REPLIES, ChatRequest, ChatResponse, Error, Health

TIMEOUT = 15.0
PER_MINUTE = 10


def create_app(classifier: Classifier | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if classifier is not None:
            app.state.classifier = classifier
            yield
        else:
            async with local_classifier() as local:
                app.state.classifier = local
                yield

    api = FastAPI(
        title="Cusort",
        version="0.2.0",
        lifespan=lifespan,
        description="Local demo for synthetic messages only. No access to customer records or transactions.",
        docs_url=None,
        redoc_url=None,
    )
    # The bundled Swagger UI 4.x renders OpenAPI 3.0 schemas.
    api.openapi_version = "3.0.3"
    api.mount("/swagger", StaticFiles(directory=swagger_ui_path), name="swagger")

    @api.get("/docs", include_in_schema=False)
    async def docs():
        return get_swagger_ui_html(
            openapi_url="/openapi.json",
            title="Cusort API",
            swagger_js_url="/swagger/swagger-ui-bundle.js",
            swagger_css_url="/swagger/swagger-ui.css",
            swagger_favicon_url="/swagger/favicon-32x32.png",
            swagger_ui_parameters={"validatorUrl": None},
        )

    @api.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "detail": "Send only a nonblank message of at most 500 characters and 600 UTF-8 bytes."
            },
        )

    @api.get("/health")
    async def health() -> Health:
        """API liveness only. Chat also requires the local model."""
        return Health()

    calls: deque[float] = deque()
    slot = asyncio.Lock()

    @api.post(
        "/api/v1/chat",
        responses={code: {"model": Error} for code in (422, 429, 502, 503, 504)},
    )
    async def chat(body: ChatRequest) -> ChatResponse:
        """Classify one synthetic message and return guidance without executing actions."""
        provider: Classifier | None = api.state.classifier
        if provider is None:
            raise HTTPException(503, "Local model unavailable.")
        now = time.monotonic()
        while calls and now - calls[0] >= 60:
            calls.popleft()
        if len(calls) >= PER_MINUTE:
            wait = math.ceil(60 - (now - calls[0]))
            raise HTTPException(
                429, "Request limit reached.", headers={"Retry-After": str(wait)}
            )
        if slot.locked():
            raise HTTPException(429, "Model busy.", headers={"Retry-After": "1"})
        async with slot:
            calls.append(now)
            try:
                async with asyncio.timeout(TIMEOUT):
                    prediction = await provider.classify(body.message)
            except TimeoutError:
                raise HTTPException(504, "Model timed out.") from None
            except Unavailable:
                raise HTTPException(503, "Local model unavailable.") from None
            except InvalidPrediction:
                raise HTTPException(502, "Invalid model output.") from None
        return ChatResponse(intent=prediction.intent, reply=REPLIES[prediction.intent])

    return api


app = create_app()
