"""Page type used by every paginated endpoint.

Bounds keep ``(page - 1) * size`` inside PostgreSQL's BIGINT range; without
them a huge ``page`` value made the OFFSET overflow and the request fail with 500.
"""

from typing import TypeVar

from fastapi import Query
from fastapi_pagination import Page as BasePage
from fastapi_pagination.customization import CustomizedPage, UseName, UseParamsFields

T = TypeVar("T")

MAX_PAGE = 1_000_000
MAX_PAGE_SIZE = 100

Page = CustomizedPage[
    BasePage[T],
    UseName("Page"),
    UseParamsFields(
        page=Query(1, ge=1, le=MAX_PAGE, description="Page number"),
        size=Query(50, ge=1, le=MAX_PAGE_SIZE, description="Page size"),
    ),
]
