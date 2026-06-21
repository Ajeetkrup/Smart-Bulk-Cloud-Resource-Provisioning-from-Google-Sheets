import csv
import io
import re

import httpx

from app.utils.exceptions import SheetFetchError, SheetValidationError

_SHEET_ID_RE = re.compile(r"/spreadsheets/d/([a-zA-Z0-9_-]+)")
_GID_RE = re.compile(r"[?&]gid=(\d+)")


def _parse_sheet_id(url: str) -> tuple[str, str | None]:
    match = _SHEET_ID_RE.search(url)
    if not match:
        raise SheetFetchError("Invalid Google Sheets URL — could not extract sheet ID.")
    sheet_id = match.group(1)
    gid_match = _GID_RE.search(url)
    gid = gid_match.group(1) if gid_match else None
    return sheet_id, gid


async def fetch_sheet(url: str) -> list[dict[str, str]]:
    sheet_id, gid = _parse_sheet_id(url)

    export_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv"
    if gid:
        export_url += f"&gid={gid}"

    async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
        response = await client.get(export_url)

    if response.status_code == 403:
        raise SheetFetchError("Sheet is not publicly accessible. Set sharing to 'Anyone with the link can view'.")
    if response.status_code != 200:
        raise SheetFetchError(f"Failed to fetch sheet (HTTP {response.status_code}).")

    reader = csv.DictReader(io.StringIO(response.text))
    rows = [dict(row) for row in reader]

    if not rows:
        raise SheetValidationError("The sheet is empty — no data rows found.")

    # Strip whitespace from all keys and values
    rows = [
        {k.strip(): v.strip() for k, v in row.items() if k}
        for row in rows
    ]

    return rows
