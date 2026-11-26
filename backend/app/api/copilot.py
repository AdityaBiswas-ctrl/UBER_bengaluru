"""GenAI Copilot endpoint for natural-language Bengaluru booking & surge explanations."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.api.pricing import _zone_to_schema
from backend.app.core.database import get_db
from backend.app.schemas.api import CopilotAskRequest, CopilotAskResponse, QuoteResponse
from backend.app.services.genai_copilot import copilot_service

router = APIRouter(prefix="/api/copilot", tags=["copilot"])


@router.post("/ask", response_model=CopilotAskResponse)
async def ask_copilot(payload: CopilotAskRequest, db: Session = Depends(get_db)):
    result = await copilot_service.answer_rider(
        db,
        prompt=payload.prompt,
        pickup_zone_code=payload.pickup_zone_code,
        dropoff_zone_code=payload.dropoff_zone_code,
        vehicle_type=payload.vehicle_type,
    )
    q = result["suggested_quote"]
    quote_schema = (
        QuoteResponse(
            pickup_zone=_zone_to_schema(q["pickup_zone"]),
            dropoff_zone=_zone_to_schema(q["dropoff_zone"]),
            distance_km=q["distance_km"],
            duration_min=q["duration_min"],
            surge_multiplier=q["surge_multiplier"],
            model_raw_usd=q["model_raw_usd"],
            supply_demand_ratio=q["supply_demand_ratio"],
            zone_demand_index=q["zone_demand_index"],
            weather_severity=q["weather_severity"],
            is_peak_hour=q["is_peak_hour"],
            is_airport_trip=q["is_airport_trip"],
            tiers=q["tiers"],
            feature_contributions=q["feature_contributions"],
        )
        if q
        else None
    )
    return CopilotAskResponse(
        answer=result["answer"],
        provider_used=result["provider_used"],
        parsed_intent=result["parsed_intent"],
        suggested_quote=quote_schema,
    )
