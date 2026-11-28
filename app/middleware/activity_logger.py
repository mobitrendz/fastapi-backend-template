"""Audit trail: one ``user_activity`` row per API request.

Pure ASGI middleware. The row is written *after* the response has been sent,
so it does not add latency for the client, and failures never affect the
request. Probe, metrics and documentation endpoints are not recorded.
"""

import structlog
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.crud.activity import create_activity
from app.db import database
from app.models.validators import NUL

logger = structlog.get_logger(__name__)

EXCLUDED_PREFIXES = ("/health", "/metrics", "/docs", "/redoc", "/openapi.json")


class ActivityLoggerMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] == "OPTIONS"
            or scope["path"].startswith(EXCLUDED_PREFIXES)
        ):
            await self.app(scope, receive, send)
            return

        state = scope.setdefault("state", {})
        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            await self._record(scope, state, status_code)

    @staticmethod
    def _storable(text: str, max_length: int) -> str:
        """Escape NUL (e.g. from ``%00``) so the request is still audited."""
        return text.replace(NUL, "\\x00")[:max_length]

    @staticmethod
    async def _record(scope: Scope, state: dict[str, object], status_code: int) -> None:
        try:
            headers = dict(scope["headers"])
            user = state.get("user")
            client = scope.get("client")
            async with database.async_session_maker() as session:
                await create_activity(
                    session=session,
                    user_id=getattr(user, "id", None),
                    method=scope["method"],
                    path=ActivityLoggerMiddleware._storable(scope["path"], 255),
                    status_code=status_code,
                    ip_address=client[0] if client else None,
                    user_agent=ActivityLoggerMiddleware._storable(
                        headers.get(b"user-agent", b"").decode("latin-1"), 1000
                    )
                    or None,
                )
        except Exception as e:
            logger.error("Failed to log user activity", error=str(e))
