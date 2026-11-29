"""Finish post-response work before the response completes (serverless).

Some work runs after the response body has been sent: the audit row written by
``ActivityLoggerMiddleware`` and FastAPI ``BackgroundTasks``. On a normal server
that is fine. On AWS Lambda the execution environment is frozen as soon as the
response is complete, so that work would be lost or delayed until a later
request.

This pure ASGI middleware holds back the *final* ``http.response.body``
message until the wrapped app has returned, so the response only completes once
everything has run. Earlier chunks of a streaming response pass through
unchanged. Enable it with ``DEFER_RESPONSE_UNTIL_COMPLETE=true``; it must be the
outermost middleware.
"""

from starlette.types import ASGIApp, Message, Receive, Scope, Send


class CompleteAfterAppMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        final_body: Message | None = None

        async def send_wrapper(message: Message) -> None:
            nonlocal final_body
            if message["type"] == "http.response.body" and not message.get(
                "more_body", False
            ):
                final_body = message
                return
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            if final_body is not None:
                await send(final_body)
