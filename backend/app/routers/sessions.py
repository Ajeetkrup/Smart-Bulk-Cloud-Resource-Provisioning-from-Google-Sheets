import uuid

from fastapi import APIRouter, Depends, Request

from app.models.api import IngestRequest, SessionResponse
from app.utils.exceptions import SessionNotFoundError

router = APIRouter(prefix="/sessions", tags=["sessions"])


def _get_graph(request: Request):
    return request.app.state.graph


def _session_status(next_nodes: tuple) -> str:
    if not next_nodes:
        return "complete"
    names = set(next_nodes)
    if "await_clarification" in names:
        return "needs_clarification"
    if "await_confirm" in names:
        return "awaiting_confirm"
    return "processing"


@router.post("", status_code=201, response_model=SessionResponse)
async def create_session(body: IngestRequest, graph=Depends(_get_graph)):
    session_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": session_id}}

    await graph.ainvoke({"sheet_url": body.sheet_url}, config=config)

    snapshot = await graph.aget_state(config)
    state = snapshot.values

    return SessionResponse(
        session_id=session_id,
        status=_session_status(snapshot.next),
        header_mapping=state.get("header_mapping"),
        header_confidence=state.get("header_confidence"),
        ambiguities=state.get("ambiguities"),
    )


@router.get("/{session_id}", response_model=SessionResponse)
async def get_session(session_id: str, graph=Depends(_get_graph)):
    config = {"configurable": {"thread_id": session_id}}
    snapshot = await graph.aget_state(config)

    if snapshot is None or not snapshot.values:
        raise SessionNotFoundError(session_id)

    state = snapshot.values
    return SessionResponse(
        session_id=session_id,
        status=_session_status(snapshot.next),
        header_mapping=state.get("header_mapping"),
        header_confidence=state.get("header_confidence"),
        ambiguities=state.get("ambiguities"),
    )


@router.delete("/{session_id}", status_code=204)
async def delete_session(session_id: str, graph=Depends(_get_graph)):
    config = {"configurable": {"thread_id": session_id}}
    # Overwrite state with empty to effectively invalidate the session
    await graph.aupdate_state(config, {}, as_node="fetch_sheet")
