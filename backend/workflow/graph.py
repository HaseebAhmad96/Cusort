"""Stateless LangGraph execution. Dependencies and identity are per invocation."""

import asyncio
import logging
import re
from dataclasses import dataclass
from typing import TypedDict

from fastapi import HTTPException
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context
from pydantic import ValidationError
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from backend import tools
from backend.knowledge.answer import answer
from backend.knowledge.search import Search
from backend.provider import Classifier, InvalidPrediction, Unavailable
from backend.routing import INTENTS
from backend.schemas import REPLIES, ChatResponse, WorkflowEvent
from backend.support.contracts import Case

from .plan import Mode, Question, Task, allowed, plan
from .verify import combine, verify

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Context:
    owner: str | None
    reader: Engine | None
    search: Search | None
    classifier: Classifier | None
    handbook: bool
    timeout: float
    resume: Case | None = None


class State(TypedDict, total=False):
    resume_pending: bool
    message: str
    tasks: list[Task]
    parts: list[ChatResponse]
    events: list[WorkflowEvent]
    result: ChatResponse


def step(state: State) -> str:
    if state.get("resume_pending"):
        return "resume"
    if len(state["tasks"]) == len(state["parts"]):
        return "verify"
    current = state["tasks"][len(state["parts"])]
    if current == "classify":
        return "classifier"
    if isinstance(current, Question):
        return "knowledge"
    return {
        "billing": "billing",
        "refund": "billing",
        "product": "knowledge",
        "tracking": "orders",
    }[INTENTS[current.name]]


async def classify(message: str, ctx: Context) -> ChatResponse:
    if ctx.classifier is None:
        raise HTTPException(503, "Local model unavailable.")
    try:
        async with asyncio.timeout(ctx.timeout):
            prediction = await ctx.classifier.classify(message)
    except TimeoutError:
        raise HTTPException(504, "Model timed out.") from None
    except Unavailable:
        raise HTTPException(503, "Local model unavailable.") from None
    except InvalidPrediction:
        raise HTTPException(502, "Invalid model output.") from None
    return ChatResponse(intent=prediction.intent, reply=REPLIES[prediction.intent])


async def lookup(task: tools.ToolCall, ctx: Context) -> ChatResponse:
    if not ctx.owner:
        raise HTTPException(
            401,
            "A valid demo token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if ctx.reader is None:
        raise HTTPException(503, "Shop database unavailable.")
    try:
        result = await asyncio.to_thread(tools.execute, ctx.reader, ctx.owner, task)
    except SQLAlchemyError:
        raise HTTPException(503, "Shop database unavailable.") from None
    except ValidationError:
        raise HTTPException(502, "Invalid shop record.") from None
    return ChatResponse(
        intent=INTENTS[task.name],
        tool=task.name,
        result=result,
        reply=result.reply()
        if result
        else "I couldn't find that reference in your demo account.",
    )


CAPABILITIES = {
    "orders": {"get_order_status", "track_shipment"},
    "billing": {"check_refund_eligibility", "get_payment_status"},
    "knowledge": {"check_product_availability", "search"},
    "classifier": {"classify"},
}


async def specialist(state: State, runtime: Runtime[Context], node: str) -> State:
    ctx = runtime.context
    tasks = state["tasks"]
    if not allowed(tasks):
        raise HTTPException(502, "Invalid task budget.")
    task = tasks[len(state["parts"])]
    operation = (
        task.name
        if isinstance(task, tools.ToolCall)
        else "search"
        if isinstance(task, Question)
        else "classify"
    )
    if operation not in CAPABILITIES[node]:
        raise HTTPException(502, "Invalid specialist assignment.")
    try:
        if isinstance(task, Question):
            if ctx.search is None:
                raise HTTPException(503, "Handbook unavailable.")
            try:
                part = await asyncio.to_thread(answer, ctx.search, task.text)
            except Exception as exc:  # noqa: BLE001 - isolate native model errors
                logger.warning("Retrieval failed (%s)", type(exc).__name__)
                raise HTTPException(503, "Handbook unavailable.") from None
        elif isinstance(task, tools.ToolCall):
            part = await lookup(task, ctx)
        else:
            part = await classify(state["message"], ctx)
        try:
            verify(task, part, ctx.search)
        except ValueError:
            raise HTTPException(502, "Evidence verification failed.") from None
        outcome = "missing" if part.tool and part.result is None else "ok"
        if part.evidence_action in ("abstain", "clarify"):
            outcome = part.evidence_action
    except HTTPException as exc:
        if exc.status_code != 503 or len(tasks) == 1:
            raise
        outcome = "unavailable"
        part = ChatResponse(intent="unclear", reply=str(exc.detail))
    event = WorkflowEvent(node=node, outcome=outcome)
    return {"parts": [*state["parts"], part], "events": [*state["events"], event]}


def finish(state: State) -> State:
    events = state["events"]
    if not state["tasks"]:
        response = state["result"]
        parts = [response]
    else:
        parts = state["parts"]
        if len(parts) != len(state["tasks"]):
            raise HTTPException(502, "Incomplete workflow.")
        if all(e.outcome == "unavailable" for e in events[1:]):
            raise HTTPException(503, "Support services unavailable.")
    partial = len(parts) > 1 and any(e.outcome != "ok" for e in events[1:])
    final = WorkflowEvent(node="verify", outcome="partial" if partial else "ok")
    result = combine(parts, [*events, final])
    if any(isinstance(p.result, tools.Shipment) for p in parts) and re.search(
        r"\b(?:who|which|what|name)\b.*\b(?:courier|carrier|carrying|delivering)\b|\b(?:courier|carrier)(?:'s)? name\b",
        state["message"],
        re.IGNORECASE,
    ):
        result.reply += "\n\nThe shop records do not include the courier's name."
    return {"result": result}


def worker(name: str):
    async def run(state: State, runtime: Runtime[Context]) -> State:
        return await specialist(state, runtime, name)

    return run


def resume(state: State, runtime: Runtime[Context]) -> State:
    case = runtime.context.resume
    if not runtime.context.owner or not case:
        raise HTTPException(403, "No review context.")
    text = f"Refund request {case.refund_id} for {case.order_id} is {case.status}. Ticket {case.ticket_id} is {case.ticket_status}."
    if case.status == "approved":
        text += " This simulated approval does not transfer money."
    reply = ChatResponse(
        intent="refund", reply=text, review_required=case.status == "pending"
    )
    return {
        "resume_pending": False,
        "result": reply,
        "events": [*state["events"], WorkflowEvent(node="resume", outcome="ok")],
    }


def build(mode: Mode):
    async def supervisor(state: State, runtime: Runtime[Context]) -> State:
        ctx = runtime.context
        if ctx.resume:
            return {
                "resume_pending": True,
                "tasks": [],
                "parts": [],
                "events": [WorkflowEvent(node="supervisor", outcome="planned")],
            }
        proposed = plan(state["message"], mode, ctx.handbook)
        if isinstance(proposed, ChatResponse):
            event = WorkflowEvent(
                node="supervisor", outcome=proposed.evidence_action or "restricted"
            )
            return {"tasks": [], "parts": [], "events": [event], "result": proposed}
        if any(isinstance(t, tools.ToolCall) for t in proposed) and not ctx.owner:
            raise HTTPException(
                401,
                "A valid demo token is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        events = [WorkflowEvent(node="supervisor", outcome="planned")]
        if mode == "basic" and ctx.handbook and proposed == ["classify"]:
            prediction = await classify(state["message"], ctx)
            events.append(WorkflowEvent(node="classifier", outcome="ok"))
            if prediction.intent in {"policy", "product"}:
                proposed = [Question(text=state["message"])]
            else:
                return {
                    "tasks": [],
                    "parts": [],
                    "events": events,
                    "result": prediction,
                }
        return {"tasks": proposed, "parts": [], "events": events}

    graph = StateGraph(State, context_schema=Context)
    graph.add_node("supervisor", supervisor)
    graph.add_edge(START, "supervisor")
    workers = list(CAPABILITIES)
    for name in workers:
        graph.add_node(name, worker(name))
    for name in ["supervisor", *workers]:
        graph.add_conditional_edges(name, step, [*workers, "verify", "resume"])
    graph.add_node("resume", resume)
    graph.add_edge("resume", "verify")
    graph.add_node("verify", finish)
    graph.add_edge("verify", END)
    return graph.compile()


async def execute(graph, message: str, ctx: Context) -> ChatResponse:
    try:
        with tracing_context(enabled=False, parent=False):
            async with asyncio.timeout(45):
                state = await graph.ainvoke(
                    {"message": message}, config={"recursion_limit": 8}, context=ctx
                )
    except GraphRecursionError:
        raise HTTPException(502, "Workflow limit exceeded.") from None
    except TimeoutError:
        raise HTTPException(504, "Support workflow timed out.") from None
    result = state["result"]
    if not ctx.handbook and ctx.resume is None:
        return result.model_copy(update={"events": None})
    return result
