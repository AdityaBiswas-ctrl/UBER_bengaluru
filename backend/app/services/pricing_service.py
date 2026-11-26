"""XGBoost + calibrated Bengaluru dynamic pricing service with feature attribution."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import xgboost as xgb
from sqlalchemy.orm import Session

from backend.app.models.domain import DriverProfile, PricingPredictionLog, ZoneState
from backend.app.services.bengaluru_zones import estimate_bengaluru_trip
from backend.app.services.matching import SpatialGridIndex
from ml_pipeline.features import (
    MODEL_FEATURES,
    VEHICLE_TIERS,
    build_feature_row,
    compute_dynamic_surge_multiplier,
    summarize_feature_contributions,
)
from ml_pipeline.train import METADATA_PATH, MODEL_PATH, train_and_track


class DynamicPricingService:
    """Loads XGBoost artifact, computes calibrated INR quotes, and attributes surge drivers."""

    def __init__(self) -> None:
        self._booster: xgb.Booster | None = None
        self._metadata: dict[str, Any] = {}

    def ensure_model_loaded(self) -> None:
        if self._booster is not None:
            return
        if not Path(MODEL_PATH).exists():
            train_and_track()
        booster = xgb.Booster()
        booster.load_model(Path(MODEL_PATH).as_posix())
        self._booster = booster
        if Path(METADATA_PATH).exists():
            self._metadata = json.loads(Path(METADATA_PATH).read_text(encoding="utf-8"))

    def reload_model(self) -> dict[str, Any]:
        self._booster = None
        self.ensure_model_loaded()
        return self._metadata

    def get_metadata(self) -> dict[str, Any]:
        if not self._metadata and Path(METADATA_PATH).exists():
            self._metadata = json.loads(Path(METADATA_PATH).read_text(encoding="utf-8"))
        return self._metadata

    def predict_raw_usd_and_contribs(
        self, feature_row: dict[str, float]
    ) -> tuple[float, list[dict[str, Any]]]:
        self.ensure_model_loaded()
        assert self._booster is not None
        row_matrix = np.array([[feature_row[col] for col in MODEL_FEATURES]], dtype=np.float32)
        dmatrix = xgb.DMatrix(row_matrix, feature_names=MODEL_FEATURES)
        pred_usd = float(self._booster.predict(dmatrix)[0])
        contribs = self._booster.predict(dmatrix, pred_contribs=True)[0]
        return max(3.0, round(pred_usd, 2)), summarize_feature_contributions(contribs)

    def quote(
        self,
        db: Session,
        *,
        pickup_lat: float,
        pickup_lng: float,
        dropoff_lat: float,
        dropoff_lng: float,
        hour_of_day: int | None = None,
        weather_override: float | None = None,
        log_prediction: bool = True,
    ) -> dict[str, Any]:
        now_ist = datetime.now(timezone.utc)
        hour = hour_of_day if hour_of_day is not None else (now_ist.hour + 5) % 24
        dow = now_ist.weekday()

        # Preliminary weather lookup from nearest zone if not explicitly overridden
        _, _, init_pickup_spec, init_dropoff_spec = estimate_bengaluru_trip(
            pickup_lat, pickup_lng, dropoff_lat, dropoff_lng, hour, 0.1
        )
        pickup_zone = db.get(ZoneState, init_pickup_spec.code)
        dropoff_zone = db.get(ZoneState, init_dropoff_spec.code)
        if pickup_zone is None or dropoff_zone is None:
            raise ValueError("Bengaluru zones are not seeded in the database.")

        weather_severity = (
            float(weather_override)
            if weather_override is not None
            else float(pickup_zone.weather_severity)
        )
        road_km, duration_min, _, _ = estimate_bengaluru_trip(
            pickup_lat, pickup_lng, dropoff_lat, dropoff_lng, hour, weather_severity
        )

        # Live zone supply/demand signals
        drivers = db.query(DriverProfile).all()
        index = SpatialGridIndex()
        index.rebuild(drivers)

        active_drivers = max(1, pickup_zone.active_driver_count)
        active_demand = max(1, pickup_zone.active_demand_count)
        supply_demand_ratio = round(min(2.8, max(0.2, active_drivers / active_demand)), 3)
        zone_demand_index = round(
            max(0.5, pickup_zone.base_demand_index * (active_demand / 12.0)), 3
        )
        is_airport = bool(pickup_zone.is_airport or dropoff_zone.is_airport)

        feature_row = build_feature_row(
            distance_km=road_km,
            duration_min=duration_min,
            hour_of_day=hour,
            day_of_week=dow,
            zone_demand_index=zone_demand_index,
            supply_demand_ratio=supply_demand_ratio,
            weather_severity=weather_severity,
            is_airport_trip=is_airport,
        )
        raw_usd, feature_contribs = self.predict_raw_usd_and_contribs(feature_row)

        # Compare ML prediction against simple distance linear anchor to gauge learned congestion pressure
        linear_anchor_usd = 3.0 + road_km * 1.55 + duration_min * 0.35
        ml_pressure = max(0.0, (raw_usd - linear_anchor_usd) / max(linear_anchor_usd, 1.0))

        surge = compute_dynamic_surge_multiplier(
            zone_demand_index=zone_demand_index,
            supply_demand_ratio=supply_demand_ratio,
            weather_severity=weather_severity,
            is_peak_hour=bool(feature_row["is_peak_hour"]),
            ml_demand_pressure=ml_pressure,
        )

        # Synchronize live zone surge in DB
        pickup_zone.surge_multiplier = surge
        db.add(pickup_zone)

        tiers: list[dict[str, Any]] = []
        for tier_code, spec in VEHICLE_TIERS.items():
            meter_fare = spec.base_inr + (road_km * spec.per_km_inr) + (duration_min * spec.per_min_inr)
            airport_fee = 120.0 if is_airport and tier_code != "auto" else (50.0 if is_airport else 0.0)
            # Blend meter base with learned XGBoost non-linear demand/time factor
            ml_blend_factor = 1.0 + min(0.22, ml_pressure * 0.6)
            base_fare_inr = max(spec.min_fare_inr, round((meter_fare + airport_fee) * ml_blend_factor, 2))
            final_fare_inr = round(base_fare_inr * surge, 2)

            nearest_matches = index.find_nearest(
                pickup_lat, pickup_lng, vehicle_type=tier_code, limit=5
            )
            if nearest_matches:
                best = nearest_matches[0]
                eta_min = best.eta_min + spec.eta_offset_min
                nearest_km = best.distance_km
                avail_count = len(nearest_matches)
            else:
                any_matches = index.find_nearest(pickup_lat, pickup_lng, limit=3)
                eta_min = (any_matches[0].eta_min + 4 + spec.eta_offset_min) if any_matches else 12
                nearest_km = any_matches[0].distance_km if any_matches else None
                avail_count = 0

            tiers.append(
                {
                    "vehicle_type": spec.code,
                    "display_name": spec.display_name,
                    "capacity": spec.capacity,
                    "base_fare_inr": base_fare_inr,
                    "surge_multiplier": surge,
                    "final_fare_inr": final_fare_inr,
                    "eta_min": eta_min,
                    "nearest_driver_km": nearest_km,
                    "available_drivers_nearby": avail_count,
                }
            )

        if log_prediction:
            mini_tier = next(t for t in tiers if t["vehicle_type"] == "mini")
            db.add(
                PricingPredictionLog(
                    zone_code=pickup_zone.code,
                    vehicle_type="mini",
                    distance_km=road_km,
                    duration_min=duration_min,
                    hour_of_day=int(feature_row["hour_of_day"]),
                    day_of_week=int(feature_row["day_of_week"]),
                    is_weekend=int(feature_row["is_weekend"]),
                    is_peak_hour=int(feature_row["is_peak_hour"]),
                    zone_demand_index=zone_demand_index,
                    supply_demand_ratio=supply_demand_ratio,
                    weather_severity=weather_severity,
                    is_airport_trip=int(feature_row["is_airport_trip"]),
                    predicted_fare_usd=raw_usd,
                    surge_multiplier=surge,
                    final_fare_inr=mini_tier["final_fare_inr"],
                )
            )
        db.commit()
        db.refresh(pickup_zone)

        return {
            "pickup_zone": pickup_zone,
            "dropoff_zone": dropoff_zone,
            "distance_km": road_km,
            "duration_min": duration_min,
            "surge_multiplier": surge,
            "model_raw_usd": raw_usd,
            "supply_demand_ratio": supply_demand_ratio,
            "zone_demand_index": zone_demand_index,
            "weather_severity": weather_severity,
            "is_peak_hour": bool(feature_row["is_peak_hour"]),
            "is_airport_trip": is_airport,
            "tiers": tiers,
            "feature_contributions": feature_contribs[:6],
        }


pricing_service = DynamicPricingService()
