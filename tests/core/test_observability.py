import logging

import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine

from app.core import logger as logger_module
from app.core import telemetry
from app.core.config import settings


def test_tracing_disabled_without_endpoint(monkeypatch):
    monkeypatch.setattr(settings, "OTEL_EXPORTER_OTLP_ENDPOINT", None)
    assert (
        telemetry.setup_tracing(
            FastAPI(), create_async_engine("postgresql+psycopg://x/y")
        )
        is False
    )


def test_tracing_enabled_with_endpoint(monkeypatch):
    from opentelemetry.exporter.otlp.proto.http import trace_exporter
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
        InMemorySpanExporter,
    )

    endpoints = []

    def fake_exporter(endpoint: str) -> InMemorySpanExporter:
        endpoints.append(endpoint)
        return InMemorySpanExporter()

    monkeypatch.setattr(trace_exporter, "OTLPSpanExporter", fake_exporter)
    monkeypatch.setattr(
        settings, "OTEL_EXPORTER_OTLP_ENDPOINT", "http://collector:4318/"
    )
    try:
        engine = create_async_engine("postgresql+psycopg://x/y")
        assert telemetry.setup_tracing(FastAPI(), engine) is True
        assert endpoints == ["http://collector:4318/v1/traces"]
        assert telemetry.current_trace_id() is None  # no active span
    finally:
        SQLAlchemyInstrumentor().uninstrument()


def test_sentry_only_initialised_with_dsn(monkeypatch):
    calls = []
    monkeypatch.setattr(telemetry.sentry_sdk, "init", lambda **kw: calls.append(kw))
    monkeypatch.setattr(settings, "SENTRY_DSN", None)
    telemetry.setup_sentry()
    assert calls == []
    monkeypatch.setattr(settings, "SENTRY_DSN", "https://key@example.ingest/1")
    telemetry.setup_sentry()
    assert calls[0]["environment"] == settings.ENVIRONMENT
    assert calls[0]["send_default_pii"] is False


@pytest.mark.parametrize("console", [True, False])
def test_setup_logging(monkeypatch, console):
    monkeypatch.setattr(logger_module, "_use_console_renderer", lambda: console)
    logger_module.setup_logging()
    root = logging.getLogger()
    assert len(root.handlers) == 1
    assert root.level == logging.getLevelName(settings.LOG_LEVEL)
    assert logging.getLogger("uvicorn.access").propagate is True
