from langgraph.checkpoint.redis.aio import AsyncRedisSaver
from langgraph.graph import END, START, StateGraph

from app.graph.nodes import (
    apply_resolutions_node,
    await_clarification_node,
    await_confirm_node,
    build_preview_node,
    fetch_sheet_node,
    finalize_output_node,
    map_headers_node,
    validate_and_detect_node,
)
from app.graph.state import ProvisioningState


def _has_ambiguities(state: ProvisioningState) -> str:
    return "await_clarification" if state.get("ambiguities") else "build_preview"


def build_graph(checkpointer: AsyncRedisSaver):
    builder = StateGraph(ProvisioningState)

    builder.add_node("fetch_sheet", fetch_sheet_node)
    builder.add_node("map_headers", map_headers_node)
    builder.add_node("validate_and_detect", validate_and_detect_node)
    builder.add_node("await_clarification", await_clarification_node)
    builder.add_node("apply_resolutions", apply_resolutions_node)
    builder.add_node("build_preview", build_preview_node)
    builder.add_node("await_confirm", await_confirm_node)
    builder.add_node("finalize_output", finalize_output_node)

    builder.add_edge(START, "fetch_sheet")
    builder.add_edge("fetch_sheet", "map_headers")
    builder.add_edge("map_headers", "validate_and_detect")

    builder.add_conditional_edges("validate_and_detect", _has_ambiguities)

    builder.add_edge("await_clarification", "apply_resolutions")
    builder.add_edge("apply_resolutions", "validate_and_detect")

    builder.add_edge("build_preview", "await_confirm")
    builder.add_edge("await_confirm", "finalize_output")
    builder.add_edge("finalize_output", END)

    return builder.compile(checkpointer=checkpointer)
