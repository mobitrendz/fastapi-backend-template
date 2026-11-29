from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi_pagination import add_pagination
from prometheus_fastapi_instrumentator import Instrumentator
from slowapi.errors import RateLimitExceeded
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import health
from app.api.v1.router import api_router as v1_router
from app.core.config import settings
from app.core.exceptions import problem, register_exception_handlers
from app.core.limiter import limiter
from app.core.logger import setup_logging
from app.core.telemetry import setup_sentry, setup_tracing
from app.db import database, initial_data
from app.middleware.activity_logger import ActivityLoggerMiddleware
from app.middleware.cloudfront_origin import CloudFrontOriginMiddleware
from app.middleware.complete_after_app import CompleteAfterAppMiddleware
from app.middleware.request_context import RequestContextMiddleware
from app.models.generic import ProblemDetail

setup_logging()
logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    logger.info("Starting", environment=settings.ENVIRONMENT, version=settings.VERSION)
    # In Docker the `prestart` job seeds data. Seeding here only helps the
    # native (hybrid) local setup and must never run in multi-replica deployments.
    if settings.ENVIRONMENT == "local":
        try:
            await initial_data.init()
        except Exception as e:
            logger.error("Seeding failed", error=str(e))
    yield
    await database.engine.dispose()
    logger.info("Shutdown complete")


async def rate_limit_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(
        exc, RateLimitExceeded
    ):  # pragma: no cover - registration guarantees type
        raise exc
    return problem(
        status=429,
        detail=f"Rate limit exceeded: {exc.detail}",
        instance=request.url.path,
        headers={"Retry-After": "60"},
    )


_PROBLEM_RESPONSE = {
    "model": ProblemDetail,
    "content": {"application/problem+json": {}},
}


def create_app() -> FastAPI:
    setup_sentry()

    app = FastAPI(
        lifespan=lifespan,
        title=settings.PROJECT_NAME,
        version=settings.VERSION,
        openapi_url="/openapi.json",
        responses={
            400: {**_PROBLEM_RESPONSE, "description": "Bad Request"},
            401: {**_PROBLEM_RESPONSE, "description": "Unauthorized"},
            403: {**_PROBLEM_RESPONSE, "description": "Forbidden"},
            404: {**_PROBLEM_RESPONSE, "description": "Not Found"},
        },
    )

    # Exceptions & rate limiting
    register_exception_handlers(app)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_handler)

    # Middleware: the last one added is the outermost.
    app.add_middleware(ActivityLoggerMiddleware)
    if settings.all_cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.all_cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["X-Request-ID"],
        )
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    if settings.ALLOWED_HOSTS != ["*"]:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.ALLOWED_HOSTS)
    app.add_middleware(RequestContextMiddleware)
    if settings.DEFER_RESPONSE_UNTIL_COMPLETE:
        app.add_middleware(CompleteAfterAppMiddleware)
    if settings.ORIGIN_VERIFY_SECRET:
        app.add_middleware(
            CloudFrontOriginMiddleware, secret=settings.ORIGIN_VERIFY_SECRET
        )

    # Routes
    app.include_router(health.router)
    app.include_router(v1_router, prefix=settings.API_V1_STR)
    add_pagination(app)

    if settings.METRICS_ENABLED:
        Instrumentator(excluded_handlers=["/health.*", "/metrics"]).instrument(
            app
        ).expose(app, include_in_schema=False)

    setup_tracing(app, database.engine)
    return app


app = create_app()
