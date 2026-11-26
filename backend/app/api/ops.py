"""MLOps, Kafka stream monitoring, surge simulation, and Evidently AI drift endpoints."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from backend.app.api.pricing import _zone_to_schema
from backend.app.core.database import get_db
from backend.app.models.domain import DriftReportRecord, PricingPredictionLog, Ride, ZoneState
from backend.app.schemas.api import (
    DriftReportOut,
    DriftRunRequest,
    SurgeSimulationRequest,
    ZoneOut,
)
from backend.app.services.genai_copilot import copilot_service
from backend.app.services.kafka_pipeline import event_pipeline
from backend.app.services.matching import SlidingWindowDemandTracker
from backend.app.services.pricing_service import pricing_service
from backend.app.services.ride_state import RideStatus
from backend.app.services.ws_manager import ws_manager
from ml_pipeline.drift_monitor import LATEST_DRIFT_HTML, run_drift_evaluation
from ml_pipeline.features import MODEL_FEATURES, compute_dynamic_surge_multiplier

router = APIRouter(prefix="/api/ops", tags=["ops"])

demand_window_tracker = SlidingWindowDemandTracker(window_seconds=300)


@router.get("/overview")
def get_ops_overview(db: Session = Depends(get_db)):
    zones = db.query(ZoneState).order_by(ZoneState.code.asc()).all()
    total_rides = db.query(Ride).count()
    active_rides = (
        db.query(Ride)
        .filter(
            Ride.status.in_(
                [
                    RideStatus.REQUESTED.value,
                    RideStatus.MATCHED.value,
                    RideStatus.ARRIVING.value,
                    RideStatus.IN_PROGRESS.value,
                ]
            )
        )
        .count()
    )
    logs_count = db.query(PricingPredictionLog).count()
    latest_drift_row = (
        db.query(DriftReportRecord).order_by(DriftReportRecord.id.desc()).first()
    )
    latest_drift = None
    if latest_drift_row is not None:
        latest_drift = DriftReportOut(
            id=latest_drift_row.id,
            dataset_drifted=latest_drift_row.dataset_drifted,
            drift_share=latest_drift_row.drift_share,
            drifted_columns=json.loads(latest_drift_row.drifted_columns_json),
            sample_size=latest_drift_row.sample_size,
            summary_text=latest_drift_row.summary_text,
            created_at=latest_drift_row.created_at,
        )

    return {
        "mlflow": pricing_service.get_metadata(),
        "kafka": event_pipeline.status(),
        "sliding_window_demand": demand_window_tracker.snapshot_all(),
        "zones": [_zone_to_schema(z) for z in zones],
        "total_rides": total_rides,
        "active_rides": active_rides,
        "prediction_logs_count": logs_count,
        "ws_connections": ws_manager.active_connections,
        "latest_drift": latest_drift,
    }


@router.post("/simulate-surge", response_model=ZoneOut)
async def simulate_surge(payload: SurgeSimulationRequest, db: Session = Depends(get_db)):
    zone = db.get(ZoneState, payload.zone_code)
    if zone is None:
        raise HTTPException(status_code=404, detail=f"Zone '{payload.zone_code}' not found")

    zone.active_demand_count = max(2, zone.active_demand_count + payload.demand_delta)
    if payload.weather_severity is not None:
        zone.weather_severity = float(payload.weather_severity)

    ratio = zone.active_driver_count / max(1, zone.active_demand_count)
    zone_demand_index = zone.base_demand_index * (zone.active_demand_count / 12.0)
    zone.surge_multiplier = compute_dynamic_surge_multiplier(
        zone_demand_index=zone_demand_index,
        supply_demand_ratio=ratio,
        weather_severity=zone.weather_severity,
        is_peak_hour=True,
        ml_demand_pressure=0.14 if payload.demand_delta > 0 else 0.0,
    )
    db.add(zone)
    db.commit()
    db.refresh(zone)

    demand_window_tracker.record_demand(zone.code, count=max(1, abs(payload.demand_delta)))
    await event_pipeline.publish(
        "uber.ride.requested",
        {
            "zone_code": zone.code,
            "simulated_demand_delta": payload.demand_delta,
            "weather_severity": zone.weather_severity,
            "surge_multiplier": zone.surge_multiplier,
        },
    )
    zone_out = _zone_to_schema(zone)
    await ws_manager.broadcast("zone_surge_updated", zone_out.model_dump(mode="json"))
    return zone_out


@router.post("/drift/run", response_model=DriftReportOut)
async def trigger_drift_check(payload: DriftRunRequest, db: Session = Depends(get_db)):
    current_df: pd.DataFrame | None = None
    if not payload.inject_shift:
        logs = (
            db.query(PricingPredictionLog)
            .order_by(PricingPredictionLog.id.desc())
            .limit(payload.sample_size)
            .all()
        )
        if len(logs) >= 25:
            current_df = pd.DataFrame(
                [
                    {
                        "distance_km": row.distance_km,
                        "duration_min": row.duration_min,
                        "hour_of_day": row.hour_of_day,
                        "day_of_week": row.day_of_week,
                        "is_weekend": row.is_weekend,
                        "is_peak_hour": row.is_peak_hour,
                        "zone_demand_index": row.zone_demand_index,
                        "supply_demand_ratio": row.supply_demand_ratio,
                        "weather_severity": row.weather_severity,
                        "is_airport_trip": row.is_airport_trip,
                    }
                    for row in logs
                ],
                columns=MODEL_FEATURES,
            )

    eval_result = run_drift_evaluation(
        current_df=current_df,
        inject_shift=payload.inject_shift,
        sample_size=payload.sample_size,
    )
    summary = await copilot_service.summarize_drift(eval_result)

    record = DriftReportRecord(
        dataset_drifted=eval_result["dataset_drifted"],
        drift_share=eval_result["drift_share"],
        drifted_columns_json=eval_result["drifted_columns_json"],
        sample_size=eval_result["sample_size"],
        summary_text=summary,
        report_html_path=eval_result["report_html_path"],
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return DriftReportOut(
        id=record.id,
        dataset_drifted=record.dataset_drifted,
        drift_share=record.drift_share,
        drifted_columns=eval_result["drifted_columns"],
        column_details=eval_result["column_details"],
        sample_size=record.sample_size,
        summary_text=record.summary_text,
        created_at=record.created_at,
    )


@router.get("/drift/html", response_class=HTMLResponse)
def get_latest_drift_html():
    path = Path(LATEST_DRIFT_HTML)
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="No Evidently AI HTML report generated yet. Trigger a drift check first.",
        )
    return HTMLResponse(content=path.read_text(encoding="utf-8"))
