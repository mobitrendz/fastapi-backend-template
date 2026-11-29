"""Accept traffic only from CloudFront and restore the real client IP.

On AWS the API is a Lambda Function URL with a public endpoint, and CloudFront
sits in front of it. CloudFront adds a secret ``X-Origin-Verify`` header to
every origin request. Requests without the right value (someone calling the
Function URL directly) get ``403`` Problem Details.

For verified requests, CloudFront also sends ``CloudFront-Viewer-Address``
(``<ip>:<port>``, IPv6 without brackets). Its IP replaces ``scope["client"]``,
so rate limiting, the audit trail and error logs see the viewer instead of a
CloudFront edge server.

Enabled when ``ORIGIN_VERIFY_SECRET`` is set.
"""

import hmac
import ipaddress

from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.exceptions import problem

VERIFY_HEADER = b"x-origin-verify"
VIEWER_ADDRESS_HEADER = b"cloudfront-viewer-address"


def parse_viewer_address(value: str) -> tuple[str, int] | None:
    """Split ``198.51.100.10:46532`` or ``2001:db8::1:46532`` into (ip, port)."""
    host, sep, port = value.strip().rpartition(":")
    if not sep or not port.isdigit():
        return None
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return None
    return str(ip), int(port)


class CloudFrontOriginMiddleware:
    def __init__(self, app: ASGIApp, *, secret: str) -> None:
        self.app = app
        self.secret = secret.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope["headers"])
        supplied = headers.get(VERIFY_HEADER, b"")
        if not hmac.compare_digest(supplied, self.secret):
            response = problem(
                status=403,
                detail="Requests must come through the public endpoint.",
                instance=scope["path"],
            )
            await response(scope, receive, send)
            return

        viewer = headers.get(VIEWER_ADDRESS_HEADER)
        if viewer is not None:
            parsed = parse_viewer_address(viewer.decode("latin-1"))
            if parsed is not None:
                scope["client"] = parsed
        await self.app(scope, receive, send)
