from fastapi import APIRouter, Depends, Request
from langgraph.types import Command

from app.models.api import ConfirmResponse
from app.utils.exceptions import SessionNotFoundError, SessionStateError

router = APIRouter(prefix="/sessions", tags=["confirm"])


def _get_graph(request: Request):
    return request.app.state.graph


@router.post("/{session_id}/confirm", response_model=ConfirmResponse)
async def confirm_session(session_id: str, graph=Depends(_get_graph)):
    config = {"configurable": {"thread_id": session_id}}
    snapshot = await graph.aget_state(config)

    if snapshot is None or not snapshot.values:
        raise SessionNotFoundError(session_id)

    if "await_confirm" not in (snapshot.next or []):
        raise SessionStateError("Session is not awaiting confirmation.")

    await graph.ainvoke(Command(resume={"confirmed": True}), config=config)

    snapshot = await graph.aget_state(config)
    final = snapshot.values.get("final_output", {})

    return ConfirmResponse(session_id=session_id, **final)
