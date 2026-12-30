"""FastAPI application lifecycle configuration.

This module creates the FastAPI application, manages startup and shutdown resources
and installs shared middleware.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from logging.config import fileConfig
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from sqlalchemy import text
from starlette.middleware.cors import CORSMiddleware

from config.v1.api_config import api_config
from core.fastapi_blueprint import connect_router as connect_router_v1
from core.v1.services.agents.graph import agent_graph
from core.v1.services.notifications.live import signals
from utils.v1.auth import AuthenticationMiddleware
from utils.v1.connections import database
from utils.v1.errors import DomainError, LoginRateLimitError

_LOG_CONF = Path(__file__).parent / "config" / "v1" / "logging.conf"
fileConfig(_LOG_CONF, disable_existing_loggers=False)

logger = logging.getLogger(__name__)


def _get_cors_origins() -> list[str]:
    """Return configured CORS origins without blank comma-separated entries."""
    return api_config.cors_origins


@asynccontextmanager
async def lifespan(_application: FastAPI) -> AsyncIterator[None]:
    """Manage startup and shutdown resources for the application."""
    logger.info("Starting application...")

    graph_start_attempted = False
    try:
        await database.connect()
        await database.check_connection()
        logger.info("Database startup check completed successfully.")
        graph_start_attempted = True
        await agent_graph.connect()
        logger.info("Agent graph checkpointing initialized successfully.")
    except BaseException:
        logger.exception("Application startup failed.")
        if graph_start_attempted:
            try:
                await agent_graph.disconnect()
            except BaseException:
                logger.exception(
                    "Agent graph cleanup after failed startup also failed."
                )
        try:
            await database.disconnect()
        except BaseException:
            logger.exception("Database cleanup after failed startup also failed.")
        raise

    notification_listener = asyncio.create_task(signals.listen())
    serving_error: BaseException | None = None
    try:
        yield
    except BaseException as error:
        serving_error = error
        raise
    finally:
        logger.info("Shutting down application...")
        cleanup_error: BaseException | None = None
        notification_listener.cancel()
        await asyncio.gather(notification_listener, return_exceptions=True)
        try:
            await agent_graph.disconnect()
        except BaseException as error:
            cleanup_error = error
            logger.exception("Agent graph cleanup during shutdown failed.")
        try:
            await database.disconnect()
        except BaseException as error:
            if cleanup_error is None:
                cleanup_error = error
            logger.exception("Database cleanup during shutdown failed.")
        if cleanup_error is None:
            logger.info("Application shutdown completed.")
        elif serving_error is None:
            raise cleanup_error


application = FastAPI(
    title=api_config.PROJECT_NAME,
    lifespan=lifespan,
)
application.add_middleware(AuthenticationMiddleware)


@application.exception_handler(RequestValidationError)
async def validation_error_handler(
    _request: Request, exception: RequestValidationError
) -> JSONResponse:
    """Report invalid fields without reflecting passwords or PATs in error input."""
    return JSONResponse(
        status_code=422,
        content={
            "detail": [
                {"loc": list(error["loc"]), "type": error["type"], "msg": error["msg"]}
                for error in exception.errors()
            ]
        },
    )


@application.exception_handler(DomainError)
async def domain_error_handler(
    _request: Request, exception: DomainError
) -> JSONResponse:
    """Convert a domain error into the standard API error response."""
    return JSONResponse(
        status_code=exception.status_code,
        headers={"Retry-After": str(exception.retry_after)}
        if isinstance(exception, LoginRateLimitError)
        else None,
        content={
            "success": False,
            "message": exception.message,
            "data": None,
            "status_code": exception.status_code,
        },
    )


@application.middleware("http")
async def request_logging_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Log request timing and expose one request ID to handlers and clients."""
    request_id = str(uuid4())
    request.state.request_id = request_id
    logger.info("rid=%s start request path=%s", request_id, request.url.path)
    start_time = time.perf_counter()

    try:
        response = await call_next(request)
    except BaseException:
        process_time_ms = (time.perf_counter() - start_time) * 1000
        logger.exception(
            "rid=%s failed_in=%.2fms",
            request_id,
            process_time_ms,
        )
        raise
    response.headers["X-Request-ID"] = request_id
    process_time_ms = (time.perf_counter() - start_time) * 1000
    logger.info(
        "rid=%s completed_in=%.2fms status_code=%s",
        request_id,
        process_time_ms,
        response.status_code,
    )
    return response


cors_origins = _get_cors_origins()
if cors_origins:
    logger.info("Adding CORS Origins")
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


application.include_router(connect_router_v1, prefix=api_config.API_VER_STR_V1)


@application.get("/health-check")
async def health_check() -> dict[str, str]:
    """Report that the application process is running."""
    return {"status": "ok", "service": "MetLife Agentic AI Backend V1"}


@application.get("/ready-check")
async def ready_check() -> Response:
    """Report whether the API can reach its database and compiled workflow."""
    if not database.is_initialized or not agent_graph.is_connected:
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    try:
        async with asyncio.timeout(2), database.session() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return JSONResponse(content={"status": "ready"})
