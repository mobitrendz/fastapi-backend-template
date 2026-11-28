"""Rate limiting (SlowAPI).

Clients are keyed by ``request.client.host``. Behind a reverse proxy this is
only the real client IP when Uvicorn runs with ``--proxy-headers`` and
``FORWARDED_ALLOW_IPS`` lists the proxy (see Dockerfile / docker-compose.yaml).

Use ``RATE_LIMIT_STORAGE_URI=redis://...`` so limits are shared between
workers and replicas; the in-memory default is per process.
"""

import sys

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import settings

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=settings.RATE_LIMIT_STORAGE_URI,
    # Disabled under pytest so tests are not throttled.
    enabled=settings.RATE_LIMIT_ENABLED and "pytest" not in sys.modules,
    headers_enabled=False,
)
