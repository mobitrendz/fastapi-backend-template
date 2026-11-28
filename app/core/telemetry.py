"""Error tracking (Sentry) and distributed tracing (OpenTelemetry).

Both are opt-in through configuration:
- ``SENTRY_DSN`` enables Sentry.
- ``OTEL_EXPORTER_OTLP_ENDPOINT`` (e.g. ``http://otel-collector:4318``)
  enables OpenTelemetry traces for FastAPI requests and SQLAlchemy queries.
  Standard ``OTEL_*`` environment variables (headers, sampler, ...) are
  honoured by the SDK.
"""

import sentry_sdk
import structlog
from fastapi import FastAPI
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import settings

logger = structlog.get_logger(__name__)


def setup_sentry() -> None:
    if not settings.SENTRY_DSN:
        return
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.ENVIRONMENT,
        release=settings.VERSION,
        traces_sample_rate=settings.SENTRY_TRACES_SAMPLE_RATE,
        send_default_pii=False,
        integrations=[FastApiIntegration()],
    )


def setup_tracing(app: FastAPI, engine: AsyncEngine) -> bool:
    if not settings.OTEL_EXPORTER_OTLP_ENDPOINT:
        return False

    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
        OTLPSpanExporter,
    )
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    resource = Resource.create(
        {
            "service.name": settings.OTEL_SERVICE_NAME or settings.STACK_NAME,
            "service.version": settings.VERSION,
            "deployment.environment.name": settings.ENVIRONMENT,
        }
    )
    provider = TracerProvider(resource=resource)
    endpoint = settings.OTEL_EXPORTER_OTLP_ENDPOINT.rstrip("/")
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces"))
    )
    trace.set_tracer_provider(provider)

    FastAPIInstrumentor.instrument_app(
        app, excluded_urls="health,metrics", tracer_provider=provider
    )
    SQLAlchemyInstrumentor().instrument(
        engine=engine.sync_engine, tracer_provider=provider
    )
    logger.info("OpenTelemetry tracing enabled", endpoint=endpoint)
    return True


def current_trace_id() -> str | None:
    """Hex trace id of the active span, for log correlation."""
    try:
        from opentelemetry import trace

        ctx = trace.get_current_span().get_span_context()
        return format(ctx.trace_id, "032x") if ctx.is_valid else None
    except Exception:  # pragma: no cover - tracing must never break requests
        return None
