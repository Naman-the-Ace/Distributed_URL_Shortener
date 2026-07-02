"""Real dependency health for the service-status UI."""

import time
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.dashboard import ServiceHealth, SystemStatusResponse
from app.services import auth

router = APIRouter(prefix="/api/v1/system", tags=["system"])


@router.get("/status", response_model=SystemStatusResponse)
def status(request: Request, user=Depends(auth.current_user), db: Session = Depends(get_db)):
    services: list[ServiceHealth] = []
    started = time.perf_counter()
    try:
        db.execute(text("SELECT 1"))
        db_status: Literal["healthy", "degraded"] = "healthy"
    except Exception:
        db_status = "degraded"
    services.append(
        ServiceHealth(name="PostgreSQL", status=db_status, latency_ms=round((time.perf_counter() - started) * 1000, 2))
    )
    started = time.perf_counter()
    try:
        request.app.state.redis_sync.ping()
        redis_status: Literal["healthy", "degraded"] = "healthy"
    except Exception:
        redis_status = "degraded"
    services.append(
        ServiceHealth(
            name="Redis / Streams", status=redis_status, latency_ms=round((time.perf_counter() - started) * 1000, 2)
        )
    )
    overall: Literal["healthy", "degraded"] = (
        "healthy" if all(item.status == "healthy" for item in services) else "degraded"
    )
    return SystemStatusResponse(
        status=overall,
        services=services,
        instance=request.app.state.settings.APP_INSTANCE_ID,
        timestamp=datetime.now(timezone.utc),
    )
