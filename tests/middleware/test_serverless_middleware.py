"""Middlewares for the AWS Lambda + CloudFront deployment."""

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.applications import Starlette
from starlette.background import BackgroundTask
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, StreamingResponse
from starlette.routing import Route
from starlette.types import Message, Scope

from app import main
from app.core.config import settings
from app.middleware.activity_logger import ActivityLoggerMiddleware
from app.middleware.cloudfront_origin import (
    CloudFrontOriginMiddleware,
    parse_viewer_address,
)
from app.middleware.complete_after_app import CompleteAfterAppMiddleware
from app.middleware.request_context import RequestContextMiddleware

SECRET = "s3cret-origin-value"


# --- CompleteAfterAppMiddleware -------------------------------------------------
async def _run(app, path: str = "/") -> tuple[list[str], list[Message]]:
    """Call `app` directly and record the order of sends and side effects."""
    events: list[str] = []
    sent: list[Message] = []
    scope: Scope = {
        "type": "http",
        "method": "GET",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 1),
        "server": ("test", 80),
        "scheme": "http",
        "http_version": "1.1",
        "root_path": "",
    }

    request_sent = False

    async def receive() -> Message:
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await asyncio.Event().wait()  # like a client that never disconnects
        raise AssertionError("unreachable")  # pragma: no cover

    async def send(message: Message) -> None:
        sent.append(message)
        if message["type"] == "http.response.body" and not message.get("more_body"):
            events.append("final-body")

    await app(scope, receive, send)
    return events, sent


def _app_with_task(events_holder: list[str]) -> Starlette:
    async def endpoint(_request: Request) -> PlainTextResponse:
        return PlainTextResponse(
            "ok", background=BackgroundTask(events_holder.append, "task")
        )

    async def stream(_request: Request) -> StreamingResponse:
        async def chunks():
            yield b"a"
            yield b"b"

        return StreamingResponse(chunks())

    return Starlette(routes=[Route("/", endpoint), Route("/stream", stream)])


@pytest.mark.asyncio
async def test_final_body_waits_for_background_task():
    side: list[str] = []
    events, _ = await _run(CompleteAfterAppMiddleware(_app_with_task(side)))
    # The task ran before the final body was released.
    assert side == ["task"]
    assert events == ["final-body"]


@pytest.mark.asyncio
async def test_without_middleware_body_is_sent_before_task():
    side: list[str] = []
    order: list[str] = []
    inner = _app_with_task(side)

    async def recorder(scope, receive, send):
        async def wrapped(message):
            if message["type"] == "http.response.body" and not message.get("more_body"):
                order.append(f"body(task_done={bool(side)})")
            await send(message)

        await inner(scope, receive, wrapped)

    await _run(recorder)
    assert order == ["body(task_done=False)"]


@pytest.mark.asyncio
async def test_streaming_chunks_pass_through_and_last_is_held():
    _, sent = await _run(CompleteAfterAppMiddleware(_app_with_task([])), "/stream")
    bodies = [m for m in sent if m["type"] == "http.response.body"]
    assert bodies[-1].get("more_body", False) is False
    assert b"".join(m.get("body", b"") for m in bodies) == b"ab"


@pytest.mark.asyncio
async def test_non_http_scope_passes_through():
    seen: list[str] = []

    async def inner(scope, _receive, _send):
        seen.append(scope["type"])

    await CompleteAfterAppMiddleware(inner)({"type": "lifespan"}, None, None)
    assert seen == ["lifespan"]


# --- CloudFrontOriginMiddleware -------------------------------------------------
def _client_echo_app() -> Starlette:
    async def endpoint(request: Request) -> JSONResponse:
        return JSONResponse({"client": request.client.host if request.client else None})

    return Starlette(routes=[Route("/", endpoint)])


def _cf_client() -> AsyncClient:
    app = CloudFrontOriginMiddleware(_client_echo_app(), secret=SECRET)
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.mark.parametrize("headers", [{}, {"X-Origin-Verify": "wrong"}])
@pytest.mark.asyncio
async def test_missing_or_wrong_secret_is_rejected(headers):
    async with _cf_client() as c:
        r = await c.get("/", headers=headers)
    assert r.status_code == 403
    assert r.headers["content-type"].startswith("application/problem+json")
    assert r.json()["status"] == 403


@pytest.mark.parametrize(
    ("viewer", "expected"),
    [
        ("198.51.100.10:46532", "198.51.100.10"),
        ("2001:db8::1:46532", "2001:db8::1"),
        ("not-an-ip:80", "127.0.0.1"),  # ignored -> transport address
    ],
)
@pytest.mark.asyncio
async def test_viewer_address_replaces_client(viewer, expected):
    async with _cf_client() as c:
        r = await c.get(
            "/",
            headers={"X-Origin-Verify": SECRET, "CloudFront-Viewer-Address": viewer},
        )
    assert r.status_code == 200
    assert r.json()["client"] == expected


@pytest.mark.asyncio
async def test_verified_request_without_viewer_header_keeps_client():
    async with _cf_client() as c:
        r = await c.get("/", headers={"X-Origin-Verify": SECRET})
    assert r.json()["client"] == "127.0.0.1"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("203.0.113.5:443", ("203.0.113.5", 443)),
        ("[2001:db8::2]:8080", ("2001:db8::2", 8080)),
        ("203.0.113.5", None),
        ("203.0.113.5:abc", None),
        (":443", None),
    ],
)
def test_parse_viewer_address(value, expected):
    assert parse_viewer_address(value) == expected


@pytest.mark.asyncio
async def test_cloudfront_non_http_scope_passes_through():
    seen: list[str] = []

    async def inner(scope, _receive, _send):
        seen.append(scope["type"])

    await CloudFrontOriginMiddleware(inner, secret=SECRET)(
        {"type": "lifespan"}, None, None
    )
    assert seen == ["lifespan"]


# --- Wiring -------------------------------------------------------------------
def _middleware_classes(app) -> list[type]:
    return [m.cls for m in app.user_middleware]


def test_serverless_middlewares_are_off_by_default():
    classes = _middleware_classes(main.create_app())
    assert CompleteAfterAppMiddleware not in classes
    assert CloudFrontOriginMiddleware not in classes


def test_serverless_middlewares_are_outermost_when_enabled(monkeypatch):
    monkeypatch.setattr(settings, "DEFER_RESPONSE_UNTIL_COMPLETE", True)
    monkeypatch.setattr(settings, "ORIGIN_VERIFY_SECRET", SECRET)
    classes = _middleware_classes(main.create_app())
    # user_middleware is ordered outermost first: the origin check runs before
    # everything else, and the response is held around the audit logger.
    order = [
        CloudFrontOriginMiddleware,
        CompleteAfterAppMiddleware,
        RequestContextMiddleware,
        ActivityLoggerMiddleware,
    ]
    assert [classes.index(cls) for cls in order] == sorted(
        classes.index(cls) for cls in order
    )
