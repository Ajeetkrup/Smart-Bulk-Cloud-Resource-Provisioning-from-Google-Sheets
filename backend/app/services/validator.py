import re
from typing import Any

from app.models.resource import REQUIRED_FIELDS, CanonicalField

_NAME_RE = re.compile(r"^[a-zA-Z0-9\-_.]+$")


def validate_row(row: dict[str, Any], row_index: int) -> list[dict[str, str]]:
    """
    Validates a single remapped row. Returns a list of field-level errors.
    Missing required fields are now flagged here as hard errors.
    """
    errors = []

    name = row.get("resource_name", "")
    if name and (len(name) > 128 or not _NAME_RE.match(name)):
        errors.append({
            "field": "resource_name",
            "message": "Must be alphanumeric with hyphens, underscores, or dots. Max 128 chars.",
        })

    for field in ("resource_type", "region", "instance_type", "environment"):
        val = row.get(field, "")
        if val and len(val) > 64:
            errors.append({"field": field, "message": f"Max 64 characters allowed."})

    raw_count = row.get("count")
    if raw_count is not None and raw_count != "":
        try:
            count = int(raw_count)
            if count < 1:
                raise ValueError
        except (ValueError, TypeError):
            errors.append({"field": "count", "message": f"Must be a positive integer, got '{raw_count}'."})

    az = row.get("availability_zone", "")
    if az and len(az) > 64:
        errors.append({"field": "availability_zone", "message": "Max 64 characters allowed."})

    for f in missing_required_fields(row):
        errors.append({"field": f, "message": "This required field is missing."})

    return errors


def coerce_row(row: dict[str, Any]) -> dict[str, Any]:
    """Type-coerces fields after validation passes."""
    result = dict(row)

    if "count" in result and result["count"] not in (None, ""):
        try:
            result["count"] = int(result["count"])
        except (ValueError, TypeError):
            pass

    if "tags" in result and isinstance(result["tags"], str):
        tags: dict[str, str] = {}
        for pair in result["tags"].split(","):
            if "=" in pair:
                k, _, v = pair.partition("=")
                tags[k.strip()] = v.strip()
        result["tags"] = tags

    return result


def missing_required_fields(row: dict[str, Any]) -> list[str]:
    return [
        f.value for f in REQUIRED_FIELDS
        if not row.get(f.value)
    ]
