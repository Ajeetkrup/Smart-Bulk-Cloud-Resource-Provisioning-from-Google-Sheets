from collections import defaultdict
from fastapi import APIRouter

from app.models.api import IngestRequest
from app.services import sheets as sheets_service

router = APIRouter(prefix="/precheck", tags=["precheck"])


@router.post("")
async def run_precheck(body: IngestRequest):
    """
    Lightweight precheck — fetches the sheet and reports, per column,
    how many rows have empty/missing values and which row numbers they are.
    No header mapping, no LLM. Runs before the agent is started.
    """
    rows = await sheets_service.fetch_sheet(body.sheet_url)

    raw_headers = list(rows[0].keys()) if rows else []
    total_rows = len(rows)

    column_issues: list[dict] = []
    for col in raw_headers:
        missing_row_numbers = [
            i + 1  # 1-based row number for the UI
            for i, row in enumerate(rows)
            if not row.get(col, "").strip()
        ]
        if missing_row_numbers:
            column_issues.append({
                "column": col,
                "missing_count": len(missing_row_numbers),
                "missing_rows": missing_row_numbers,
            })

    row_signatures = defaultdict(list)
    for i, row in enumerate(rows):
        sig = tuple(str(row.get(col, "")).strip() for col in raw_headers)
        row_signatures[sig].append(i + 1)

    duplicate_groups = [
        {"row_indices": indices}
        for sig, indices in row_signatures.items()
        if len(indices) > 1
    ]

    return {
        "total_rows": total_rows,
        "columns": raw_headers,
        "column_issues": column_issues,
        "duplicate_groups": duplicate_groups,
    }
