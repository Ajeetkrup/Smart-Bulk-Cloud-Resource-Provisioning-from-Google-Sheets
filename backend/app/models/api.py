from typing import Any
from pydantic import BaseModel


class IngestRequest(BaseModel):
    sheet_url: str


class ClarifyRequest(BaseModel):
    # Maps ambiguity_id to the user-chosen resolved value
    resolutions: dict[str, str]


class AmbiguityOut(BaseModel):
    ambiguity_id: str
    type: str  # "header" | "value" | "missing"
    field: str
    row_indices: list[int]
    current_value: str | None
    question: str
    options: list[str]


class SessionResponse(BaseModel):
    session_id: str
    status: str  # "processing" | "needs_clarification" | "awaiting_confirm" | "complete" | "error"
    header_mapping: dict[str, str | None] | None = None
    header_confidence: dict[str, float] | None = None
    ambiguities: list[AmbiguityOut] | None = None


class PreviewResponse(BaseModel):
    session_id: str
    total_rows: int
    valid_rows: int
    invalid_rows: int
    resources: list[dict[str, Any]]
    errors: list[dict[str, Any]]


class ConfirmResponse(BaseModel):
    session_id: str
    confirmed_at: str
    total: int
    provisioned: int
    skipped: int
    resources: list[dict[str, Any]]
    errors: list[dict[str, Any]]


class HealthResponse(BaseModel):
    status: str
    redis: str
