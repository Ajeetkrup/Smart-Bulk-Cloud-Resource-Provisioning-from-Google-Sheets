from fastapi import APIRouter, Depends, Request

from app.models.api import PreviewResponse
from app.utils.exceptions import SessionNotFoundError, SessionStateError

router = APIRouter(prefix="/sessions", tags=["preview"])


def _get_graph(request: Request):
    return request.app.state.graph


@router.get("/{session_id}/preview", response_model=PreviewResponse)
async def get_preview(session_id: str, graph=Depends(_get_graph)):
    config = {"configurable": {"thread_id": session_id}}
    snapshot = await graph.aget_state(config)

    if snapshot is None or not snapshot.values:
        raise SessionNotFoundError(session_id)

    preview = snapshot.values.get("preview")
    if not preview:
        raise SessionStateError("Preview is not available yet. Resolve all clarifications first.")

    return PreviewResponse(session_id=session_id, **preview)
