from typing import Any, TypedDict


class ProvisioningState(TypedDict, total=False):
    sheet_url: str
    raw_rows: list[dict[str, str]]
    header_mapping: dict[str, str | None]      # raw_col → canonical field
    header_confidence: dict[str, float]         # raw_col → 0.0–1.0
    validated_rows: list[dict[str, Any]]        # remapped + coerced rows
    validation_errors: list[dict[str, Any]]     # hard format errors per row
    ambiguities: list[dict[str, Any]]           # detected ambiguities
    resolved_ambiguities: dict[str, str]        # ambiguity_id → resolved value
    resolved_fields: list[tuple[str, str]]      # (type, field) pairs already resolved — skip on re-run
    resolved_values: dict[str, str]             # field → value for all resolved `missing`/`value` types — survive remap
    preview: dict[str, Any] | None
    final_output: dict[str, Any] | None
