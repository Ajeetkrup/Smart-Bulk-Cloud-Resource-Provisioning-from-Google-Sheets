from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse


class SessionNotFoundError(HTTPException):
    def __init__(self, session_id: str):
        super().__init__(status_code=404, detail=f"Session '{session_id}' not found or expired.")


class SessionStateError(HTTPException):
    def __init__(self, message: str):
        super().__init__(status_code=409, detail=message)


class SheetFetchError(HTTPException):
    def __init__(self, message: str):
        super().__init__(status_code=400, detail=message)


class SheetValidationError(HTTPException):
    def __init__(self, message: str):
        super().__init__(status_code=422, detail=message)


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected error occurred.", "error": str(exc)},
    )
