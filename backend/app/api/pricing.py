"""Dynamic pricing quote endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.schemas.api import QuoteRequest, QuoteResponse, ZoneOut
from backend.app.services.pricing_service import pricing_service

router = APIRouter(prefix="/api/pricing", tags=["pricing"])


def _zone_to_schema(z) -> ZoneOut:
    return ZoneOut(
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


@router.post("/quote", response_model=QuoteResponse)
def get_quote(payload: QuoteRequest, db: Session = Depends(get_db)):
    data = pricing_service.quote(
        db,
        pickup_lat=payload.pickup_lat,
        pickup_lng=payload.pickup_lng,
        dropoff_lat=payload.dropoff_lat,
        dropoff_lng=payload.dropoff_lng,
        hour_of_day=payload.hour_of_day,
        weather_override=payload.weather_severity,
    )
    return QuoteResponse(
        pickup_zone=_zone_to_schema(data["pickup_zone"]),
        dropoff_zone=_zone_to_schema(data["dropoff_zone"]),
        distance_km=data["distance_km"],
        duration_min=data["duration_min"],
        surge_multiplier=data["surge_multiplier"],
        model_raw_usd=data["model_raw_usd"],
        supply_demand_ratio=data["supply_demand_ratio"],
        zone_demand_index=data["zone_demand_index"],
        weather_severity=data["weather_severity"],
        is_peak_hour=data["is_peak_hour"],
        is_airport_trip=data["is_airport_trip"],
        tiers=data["tiers"],
        feature_contributions=data["feature_contributions"],
    )
