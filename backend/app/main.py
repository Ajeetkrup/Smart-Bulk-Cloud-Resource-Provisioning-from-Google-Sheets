import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.redis.aio import AsyncRedisSaver

from app.config import settings
from app.graph.builder import build_graph
from app.models.api import HealthResponse
from app.routers import clarify, confirm, precheck, preview, sessions
from app.utils.exceptions import unhandled_exception_handler

logging.basicConfig(level=settings.log_level)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with AsyncRedisSaver.from_conn_string(settings.redis_url) as checkpointer:
        await checkpointer.setup()
        app.state.graph = build_graph(checkpointer)
        yield


app = FastAPI(title="Cloud Resource Provisioning API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_exception_handler(Exception, unhandled_exception_handler)

app.include_router(sessions.router)
app.include_router(precheck.router)
app.include_router(clarify.router)
app.include_router(preview.router)
app.include_router(confirm.router)


@app.get("/health", response_model=HealthResponse)
async def health():
    try:
        import redis.asyncio as aioredis
        r = aioredis.from_url(settings.redis_url)
        await r.ping()
        await r.aclose()
        redis_status = "ok"
    except Exception:
        redis_status = "unreachable"

    return HealthResponse(status="ok", redis=redis_status)
