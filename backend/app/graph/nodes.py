import json
import uuid
from typing import Any

from langchain_groq import ChatGroq
from langgraph.types import interrupt

from app.config import settings
from app.graph.state import ProvisioningState
from app.models.resource import HEADER_ALIASES, REQUIRED_FIELDS
from app.services import sheets as sheets_service
from app.services.validator import coerce_row, validate_row

_llm = ChatGroq(
    model=settings.llm_model,
    temperature=0,
    api_key=settings.groq_api_key,
    model_kwargs={"response_format": {"type": "json_object"}},
)

_HEADER_MAP_PROMPT = """You are a cloud infrastructure data normalizer.

Map each raw column header to one of the canonical fields below, or null if there is no reasonable match.
Use the sample rows provided to better infer the meaning of each column.
Check if any column can be included in tag or not

Canonical fields:
- resource_name: name/identifier of the resource
- resource_type: kind of resource (VM, bucket, database, etc.)
- region: geographic region
- instance_type: size/tier/SKU of the resource
- count: number of instances to provision
- environment: deployment environment (dev/staging/prod/etc.)
- availability_zone: sub-region availability zone
- tags: key-value metadata labels or any new column that can be added in the tag column

Raw headers: {headers}

Sample rows (first {sample_count} rows):
{sample_rows}

Respond with JSON only:
{{
  "mappings": [
    {{"original": "<header>", "canonical": "<field or null>", "confidence": <0.0-1.0>}}
  ]
}}"""

_AMBIGUITY_QUESTIONS_PROMPT = """You are helping a user clarify cloud resource provisioning data.

For each item below, generate a short, friendly clarification question.
Group rows that share the same issue into a single question.

Issues:
{issues}

Respond with JSON only:
{{
  "questions": [
    {{"issue_id": "<id>", "question": "<question text>", "options": ["<option1>", "<option2>"]}}
  ]
}}"""


# Known column names that natively carry key=value tag strings
_NATIVE_TAG_COLS = {"tags", "labels", "metadata", "annotations"}


def remap_row(raw_row: dict, mapping: dict) -> dict:
    """
    Remap a raw sheet row using the header mapping.

    Handles the case where multiple columns are mapped to 'tags':
    - If the original column is a known tag column (tags/labels/metadata/annotations),
      its value is kept as-is and coerce_row will parse 'key=value' pairs from it.
    - Any other column mapped to 'tags' is stored as {col_name: value} directly,
      so a column like 'project' → tags becomes tags: {"project": "payments"}.
    Multiple such columns are merged together.
    """
    result: dict = {}
    tag_dict: dict[str, str] = {}

    for raw_col, value in raw_row.items():
        canonical = mapping.get(raw_col)
        if not canonical:
            continue

        if canonical == "tags":
            if raw_col.lower() in _NATIVE_TAG_COLS:
                # Parse key=value pairs in coerce_row; store raw string for now
                existing = result.get("tags", "")
                if existing:
                    # Concatenate multiple native tag strings with comma separator
                    result["tags"] = f"{existing},{value}" if value else existing
                else:
                    result["tags"] = value
            else:
                # Use column name as the tag key
                if value not in (None, ""):
                    tag_dict[raw_col] = str(value)
        else:
            result[canonical] = value

    # Merge extra tag columns into the tags dict
    if tag_dict:
        # Parse any existing native tag string first
        existing_tags: dict[str, str] = {}
        native_str = result.get("tags", "")
        if isinstance(native_str, str) and native_str:
            for pair in native_str.split(","):
                if "=" in pair:
                    k, _, v = pair.partition("=")
                    existing_tags[k.strip()] = v.strip()
        elif isinstance(native_str, dict):
            existing_tags = native_str
        existing_tags.update(tag_dict)
        result["tags"] = existing_tags  # already a dict — coerce_row skips string parse

    return result


async def fetch_sheet_node(state: ProvisioningState) -> dict:
    rows = await sheets_service.fetch_sheet(state["sheet_url"])
    return {"raw_rows": rows}


async def map_headers_node(state: ProvisioningState) -> dict:
    raw_headers = list(state["raw_rows"][0].keys())
    mapping: dict[str, str | None] = {}
    confidence: dict[str, float] = {}

    unresolved = []
    for h in raw_headers:
        alias = HEADER_ALIASES.get(h.lower())
        if alias:
            mapping[h] = alias
            confidence[h] = 1.0
        else:
            unresolved.append(h)

    if unresolved:
        sample_rows = state["raw_rows"][:5]
        prompt = _HEADER_MAP_PROMPT.format(
            headers=json.dumps(unresolved),
            sample_count=len(sample_rows),
            sample_rows=json.dumps(sample_rows, indent=2),
        )
        response = await _llm.ainvoke(prompt)
        data = json.loads(response.content)
        for item in data.get("mappings", []):
            orig = item["original"]
            canonical = item.get("canonical")
            mapping[orig] = canonical
            if canonical == "tags" and orig.lower() not in _NATIVE_TAG_COLS:
                confidence[orig] = 0.0
            else:
                confidence[orig] = float(item.get("confidence", 0.0))

    return {"header_mapping": mapping, "header_confidence": confidence}


async def validate_and_detect_node(state: ProvisioningState) -> dict:
    mapping = state["header_mapping"]
    confidence = state["header_confidence"]
    threshold = settings.llm_confidence_threshold

    # Remap raw rows using the current header mapping
    validated_rows: list[dict] = []
    for raw_row in state["raw_rows"]:
        remapped = remap_row(raw_row, mapping)
        validated_rows.append(coerce_row(remapped))

    # Collect hard validation errors
    validation_errors: list[dict] = []
    seen_names: dict[str, int] = {}
    
    for i, row in enumerate(validated_rows):
        errs = validate_row(row, i)
        
        name = row.get("resource_name")
        if name:
            if name in seen_names:
                errs.append({
                    "field": "resource_name",
                    "message": f"Duplicate resource name found. Also used in data row {seen_names[name] + 1}."
                })
            else:
                seen_names[name] = i
                
        if errs:
            validation_errors.append({"row_index": i, "errors": errs})

    # --- Build ambiguities ---
    ambiguities: list[dict] = []
    issues_for_llm: list[dict] = []

    # 1. Low-confidence header mappings AND custom tag mappings
    for raw_col, conf in confidence.items():
        canonical = mapping.get(raw_col)
        if canonical == "tags" and raw_col.lower() not in _NATIVE_TAG_COLS and conf < 1.0:
            ambiguities.append({
                "ambiguity_id": str(uuid.uuid4()),
                "type": "header",
                "field": "tags",
                "row_indices": [-1],
                "current_value": raw_col,
                "question": f"Should we include the column '{raw_col}' as a tag?",
                "options": ["Yes", "No"],
            })
        elif conf < threshold:
            issue_id = str(uuid.uuid4())
            issues_for_llm.append({
                "issue_id": issue_id,
                "type": "header",
                "field": canonical or "unknown",
                "raw_col": raw_col,
                "current_value": canonical,
                "confidence": conf,
            })

    # 2. Use LLM to generate questions for header-level issues
    if issues_for_llm:
        prompt = _AMBIGUITY_QUESTIONS_PROMPT.format(issues=json.dumps(issues_for_llm))
        response = await _llm.ainvoke(prompt)
        data = json.loads(response.content)
        questions_by_id = {q["issue_id"]: q for q in data.get("questions", [])}

        for issue in issues_for_llm:
            q = questions_by_id.get(issue["issue_id"], {})
            ambiguities.append({
                "ambiguity_id": issue["issue_id"],
                "type": issue["type"],
                "field": issue["field"],
                "row_indices": [-1],  # header-level, not row-specific
                "current_value": issue["raw_col"],
                "question": q.get("question", f"Please confirm the mapping for column '{issue['raw_col']}'."),
                "options": q.get("options", [issue["field"], "ignore"]),
            })

    return {
        "validated_rows": validated_rows,
        "validation_errors": validation_errors,
        "ambiguities": ambiguities,
    }


async def await_clarification_node(state: ProvisioningState) -> dict:
    resolved = interrupt({"ambiguities": state["ambiguities"]})
    return {"resolved_ambiguities": resolved.get("resolutions", {})}


async def apply_resolutions_node(state: ProvisioningState) -> dict:
    resolutions = state.get("resolved_ambiguities", {})
    ambiguities_by_id = {a["ambiguity_id"]: a for a in state.get("ambiguities", [])}

    new_mapping = dict(state["header_mapping"])
    new_confidence = dict(state["header_confidence"])
    new_rows = [dict(r) for r in state["validated_rows"]]
    header_changed = False

    for amb_id, value in resolutions.items():
        amb = ambiguities_by_id.get(amb_id)
        if not amb:
            continue

        if amb["type"] == "header":
            raw_col = amb["current_value"]
            if value.lower() == "yes":
                new_mapping[raw_col] = amb["field"]
            elif value.lower() == "no":
                new_mapping[raw_col] = None
            else:
                new_mapping[raw_col] = None if value == "ignore" else value
            new_confidence[raw_col] = 1.0
            header_changed = True
        else:
            for idx in amb["row_indices"]:
                if 0 <= idx < len(new_rows):
                    new_rows[idx][amb["field"]] = value

    # If any header changed, re-remap all rows from raw
    if header_changed:
        new_rows = []
        for raw_row in state["raw_rows"]:
            remapped = remap_row(raw_row, new_mapping)
            new_rows.append(coerce_row(remapped))

    return {
        "header_mapping": new_mapping,
        "header_confidence": new_confidence,
        "validated_rows": new_rows,
        "ambiguities": [],
        "resolved_ambiguities": {},
    }


async def build_preview_node(state: ProvisioningState) -> dict:
    valid_resources = []
    error_rows = []

    error_index = {e["row_index"]: e["errors"] for e in state.get("validation_errors", [])}

    for i, row in enumerate(state["validated_rows"]):
        if i in error_index:
            error_rows.append({"row_index": i, "data": row, "errors": error_index[i]})
        else:
            valid_resources.append({"id": str(uuid.uuid4()), **row})

    preview = {
        "total_rows": len(state["validated_rows"]),
        "valid_rows": len(valid_resources),
        "invalid_rows": len(error_rows),
        "resources": valid_resources,
        "errors": error_rows,
    }
    return {"preview": preview}


async def await_confirm_node(state: ProvisioningState) -> dict:
    interrupt({"preview": state["preview"]})
    return {}


async def finalize_output_node(state: ProvisioningState) -> dict:
    from datetime import datetime, timezone

    preview = state["preview"]
    final = {
        "confirmed_at": datetime.now(timezone.utc).isoformat(),
        "total": preview["total_rows"],
        "provisioned": preview["valid_rows"],
        "skipped": preview["invalid_rows"],
        "resources": preview["resources"],
        "errors": preview["errors"],
    }
    return {"final_output": final}
