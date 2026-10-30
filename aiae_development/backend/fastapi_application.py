"""FastAPI application lifecycle configuration.

This module creates the FastAPI application, manages startup and shutdown resources
and installs shared middleware.
"""

import logging
import logging.config
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.middleware.cors import CORSMiddleware

from config.v1.api_config import api_config
from core.fastapi_blueprint import connect_router as connect_router_v1
from core.v1.services.agents.graph import agent_graph
from utils.v1.connections import database
from utils.v1.errors import DomainError, InternalServerException

_LOG_CONF = Path(__file__).parent / "config" / "v1" / "logging.conf"
logging.config.fileConfig(_LOG_CONF, disable_existing_loggers=False)

logger = logging.getLogger(__name__)
SERVICE_NAME = "MetLife Agentic AI Backend V1"


def _get_cors_origins() -> list[str]:
    """Return configured CORS origins without blank comma-separated entries."""
    if not api_config.BACKEND_CORS_ORIGINS:
        return []

    return [
        origin
        for origin in (
            value.strip() for value in api_config.BACKEND_CORS_ORIGINS.split(",")
        )
        if origin
    ]


@asynccontextmanager
async def lifespan(application_instance: FastAPI) -> AsyncIterator[None]:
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
    except Exception:
        logger.exception("Application startup failed.")
        if graph_start_attempted:
            try:
                await agent_graph.disconnect()
            except Exception:
                logger.exception(
                    "Agent graph cleanup after failed startup also failed."
                )
        try:
            await database.disconnect()
        except Exception:
            logger.exception("Database cleanup after failed startup also failed.")
        raise

    serving_error: BaseException | None = None
    try:
        yield
    except BaseException as error:
        serving_error = error
        raise
    finally:
        logger.info("Shutting down application...")
        cleanup_error: BaseException | None = None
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
    openapi_url="/openapi.json",
    lifespan=lifespan,
)


@application.exception_handler(InternalServerException)
async def internal_server_exception_handler(
    _request: Request, exception: InternalServerException
) -> JSONResponse:
    """Run the internal server exception handler step for this module."""
    message = exception.message or "Internal Server Error"
    return JSONResponse(status_code=500, content={"message": message})


@application.exception_handler(DomainError)
async def domain_error_handler(
    _request: Request, exception: DomainError
) -> JSONResponse:
    """Run the domain error handler step for this module."""
    return JSONResponse(
        status_code=exception.status_code,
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
    """Run the request logging middleware step for this module."""
    request_id = str(uuid4())
    request.state.request_id = request_id
    logger.info("rid=%s start request path=%s", request_id, request.url.path)
    start_time = time.perf_counter()

    response = await call_next(request)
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
def health_check() -> dict[str, str]:
    """Run the health check step for this module."""
    return {"status": "ok", "service": SERVICE_NAME}
