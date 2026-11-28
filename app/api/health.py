"""Liveness and readiness probes (outside the versioned API)."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.db.database import check_database
from app.models.generic import HealthStatus

router = APIRouter(prefix="/health", tags=["Health Check"])


@router.get("", response_model=HealthStatus)
@router.get("/live", response_model=HealthStatus)
async def liveness() -> HealthStatus:
    """The process is up and serving requests. Does not check dependencies."""
    return HealthStatus(status="ok")


@router.get(
    "/ready",
    response_model=HealthStatus,
    responses={503: {"model": HealthStatus, "description": "A dependency is down"}},
)
async def readiness() -> HealthStatus | JSONResponse:
    """Dependencies (database) are reachable; safe to receive traffic."""
    db_ok = await check_database()
    body = HealthStatus(
        status="ok" if db_ok else "unavailable",
        checks={"database": "ok" if db_ok else "unavailable"},
    )
    if not db_ok:
        return JSONResponse(status_code=503, content=body.model_dump())
    return body
