from fastapi import APIRouter, Depends, Request
from langgraph.types import Command

from app.models.api import AmbiguityOut, ClarifyRequest
from app.utils.exceptions import SessionNotFoundError, SessionStateError

router = APIRouter(prefix="/sessions", tags=["clarifications"])


def _get_graph(request: Request):
    return request.app.state.graph


@router.get("/{session_id}/clarifications")
async def get_clarifications(session_id: str, graph=Depends(_get_graph)):
    config = {"configurable": {"thread_id": session_id}}
    snapshot = await graph.aget_state(config)

    if snapshot is None or not snapshot.values:
        raise SessionNotFoundError(session_id)

    ambiguities = snapshot.values.get("ambiguities", [])
    return {"session_id": session_id, "ambiguities": ambiguities}


@router.post("/{session_id}/clarifications")
async def submit_clarifications(
    session_id: str, body: ClarifyRequest, graph=Depends(_get_graph)
):
    config = {"configurable": {"thread_id": session_id}}
    snapshot = await graph.aget_state(config)

    if snapshot is None or not snapshot.values:
        raise SessionNotFoundError(session_id)

    if "await_clarification" not in (snapshot.next or []):
        raise SessionStateError("Session is not awaiting clarifications.")

    await graph.ainvoke(
        Command(resume={"resolutions": body.resolutions}),
        config=config,
    )

    snapshot = await graph.aget_state(config)
    state = snapshot.values
    next_nodes = snapshot.next or []

    status = (
        "needs_clarification" if "await_clarification" in next_nodes
        else "awaiting_confirm" if "await_confirm" in next_nodes
        else "complete"
    )

    return {
        "session_id": session_id,
        "status": status,
        "ambiguities": state.get("ambiguities", []),
    }
