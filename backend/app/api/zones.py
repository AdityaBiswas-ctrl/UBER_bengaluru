"""Bengaluru zone status endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.models.domain import ZoneState
from backend.app.schemas.api import ZoneOut

router = APIRouter(prefix="/api/zones", tags=["zones"])


@router.get("", response_model=list[ZoneOut])
def list_zones(db: Session = Depends(get_db)):
    zones = db.query(ZoneState).order_by(ZoneState.code.asc()).all()
    return [
        ZoneOut(
            code=z.code,
            name=z.name,
            lat=z.lat,
            lng=z.lng,
            radius_km=z.radius_km,
            is_airport=z.is_airport,
            congestion_factor=z.congestion_factor,
            base_demand_index=z.base_demand_index,
            active_demand_count=z.active_demand_count,
            active_driver_count=z.active_driver_count,
            weather_severity=z.weather_severity,
            surge_multiplier=z.surge_multiplier,
            description=z.description,
        )
        for z in zones
    ]
