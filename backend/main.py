import asyncio
import logging
import math
import re
import time
from collections import deque
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from dotenv import dotenv_values
from fastapi import FastAPI, Header, HTTPException, Request, Security
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from swagger_ui_bundle import swagger_ui_path

from . import tools
from .db.connection import engine
from .demo import demo_tokens, identify
from .knowledge.answer import answer, guard
from .knowledge.embed import Encoder
from .knowledge.search import Search
from .provider import Classifier, InvalidPrediction, Unavailable, local_classifier
from .routing import INTENTS, route
from .schemas import REPLIES, ChatResponse, Error, Health, SessionChat
from .support import api as support
from .support import memory
from .support.reviews import STAFF
from .workflow import graph

TIMEOUT = 15.0
PER_MINUTE = 10
logger = logging.getLogger(__name__)


bearer = HTTPBearer(
    auto_error=False, description="Local synthetic shopper token for tool calls"
)


def create_app(
    classifier: Classifier | None = None,
    *,
    reader: Engine | None = None,
    tokens: dict[str, str] | None = None,
    writer: Engine | None = None,
    reviewer: Engine | None = None,
    staff_token: str | None = None,
    handbook: bool = False,
    workflow: Literal["phase5", "basic", "enhanced"] = "enhanced",
) -> FastAPI:
    runner = None if workflow == "phase5" else graph.build(workflow)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.tokens = demo_tokens() if tokens is None else tokens
        credential = staff_token
        if tokens is None and credential is None:
            credential = dotenv_values(".env", interpolate=False).get(
                "CUSORT_STAFF_TOKEN"
            )
        app.state.staff = (
            {credential: STAFF}
            if credential and len(credential) == 64 and credential.isascii()
            else {}
        )
        if app.state.staff.keys() & app.state.tokens.keys():
            raise RuntimeError("Staff and customer credentials must be distinct")
        app.state.writer = writer
        app.state.reviewer = reviewer
        if tokens is None:
            for role in ("writer", "reviewer"):
                if getattr(app.state, role) is None:
                    try:
                        setattr(app.state, role, engine(role))
                    except RuntimeError:
                        logger.warning(
                            "Local support role unavailable. Check backend.db.access."
                        )
        app.state.reader = reader
        app.state.search = None
        if reader is None and (app.state.tokens or handbook):
            try:
                app.state.reader = engine("reader")
            except RuntimeError:
                pass  # Missing database credentials. Classification remains available.
        try:
            if handbook and app.state.reader is not None:
                try:
                    app.state.search = Search(app.state.reader, Encoder())
                except Exception as exc:  # noqa: BLE001 - isolate native tokenizer and ONNX failures
                    logger.warning(
                        "Handbook startup failed (%s). Check model and handbook files.",
                        type(exc).__name__,
                    )
            if classifier is not None:
                app.state.classifier = classifier
                yield
            else:
                async with local_classifier() as local:
                    app.state.classifier = local
                    yield
        finally:
            for provided, pool in (
                (writer, app.state.writer),
                (reviewer, app.state.reviewer),
            ):
                if provided is None and pool is not None:
                    pool.dispose()
            if reader is None and app.state.reader is not None:
                app.state.reader.dispose()

    api = FastAPI(
        title="Cusort",
        version="0.7.0",
        lifespan=lifespan,
        description="Synthetic shop. Use a shopper token for conversations and refund submissions, or staff credentials for review. Saved chat turns require an Idempotency-Key. No money moves.",
        docs_url=None,
        redoc_url=None,
    )
    api.include_router(support.router)

    @api.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError):
        if isinstance(exc, IntegrityError):
            return JSONResponse(
                status_code=409, content={"detail": "Conflicting record."}
            )
        return JSONResponse(
            status_code=503, content={"detail": "Support storage unavailable."}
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
                "detail": "Invalid request. Check required fields, lengths and headers in the API documentation."
            },
        )

    @api.get("/health")
    async def health() -> Health:
        """API liveness only. Model and database availability are independent."""
        return Health()

    calls: deque[float] = deque()
    slot = asyncio.Lock()

    @api.post(
        "/api/v1/chat",
        responses={code: {"model": Error} for code in (401, 422, 429, 502, 503, 504)},
        response_model_exclude_none=True,
    )
    async def chat(
        body: SessionChat,
        auth: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
        request: Request,
        key: Annotated[
            str | None,
            Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9._-]{8,64}$"),
        ] = None,
    ) -> ChatResponse:
        """Run a bounded workflow over scoped shop tools and public evidence."""
        provider: Classifier | None = api.state.classifier
        now = time.monotonic()
        while calls and now - calls[0] >= 60:
            calls.popleft()
        if len(calls) >= PER_MINUTE:
            wait = math.ceil(60 - (now - calls[0]))
            raise HTTPException(
                429, "Request limit reached.", headers={"Retry-After": str(wait)}
            )
        if slot.locked():
            raise HTTPException(429, "Chat busy.", headers={"Retry-After": "1"})
        async with slot:
            calls.append(now)
            if runner is not None:
                context = graph.Context(
                    owner=identify(api.state.tokens, auth.credentials if auth else ""),
                    reader=api.state.reader,
                    search=api.state.search,
                    classifier=provider,
                    handbook=handbook,
                    timeout=TIMEOUT,
                )
                if body.conversation_id:
                    access = support.authorize(request, auth)
                    if not key:
                        raise HTTPException(
                            422, "Saved messages require an Idempotency-Key."
                        )
                    return await memory.chat(
                        runner,
                        context,
                        access.pool,
                        body.conversation_id,
                        body.message,
                        key,
                    )
                return await graph.execute(runner, body.message, context)
            # Frozen Phase 5 comparison path. The client cannot select a workflow.
            plan = route(body.message)
            if isinstance(plan, ChatResponse):
                return plan
            if plan is not None:
                customer = identify(api.state.tokens, auth.credentials if auth else "")
                if not customer:
                    raise HTTPException(
                        401,
                        "A valid demo token is required.",
                        headers={"WWW-Authenticate": "Bearer"},
                    )
                if api.state.reader is None:
                    raise HTTPException(503, "Shop database unavailable.")
                try:
                    result = await asyncio.to_thread(
                        tools.execute, api.state.reader, customer, plan
                    )
                except SQLAlchemyError:
                    raise HTTPException(503, "Shop database unavailable.") from None
                except ValidationError:
                    raise HTTPException(502, "Invalid shop record.") from None
                return ChatResponse(
                    intent=INTENTS[plan.name],
                    tool=plan.name,
                    result=result,
                    reply=result.reply()
                    if result
                    else "I couldn't find that reference in your demo account.",
                )
            if handbook:
                guarded = guard(body.message)
                if guarded:
                    return guarded
                if not re.fullmatch(
                    r"(hi|hello|hey|thanks|thank you|help|where is my order|track my order|check my order|refund my order)[.!? ]*",
                    body.message,
                    re.IGNORECASE,
                ):
                    if api.state.search is None:
                        raise HTTPException(503, "Handbook unavailable.")
                    try:
                        return await asyncio.to_thread(
                            answer, api.state.search, body.message
                        )
                    except Exception as exc:  # noqa: BLE001 - redact native model and DB errors
                        logger.warning(
                            "Handbook query failed (%s).", type(exc).__name__
                        )
                        raise HTTPException(503, "Handbook unavailable.") from None
            if provider is None:
                raise HTTPException(503, "Local model unavailable.")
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


app = create_app(handbook=True)
