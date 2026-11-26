"""Shared feature definitions and domain transforms for training and serving.

Keeping feature schema and engineering in one module eliminates training-serving skew
between the MLflow training pipeline and the FastAPI pricing service.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

MODEL_FEATURES: list[str] = [
    "distance_km",
    "duration_min",
    "hour_of_day",
    "day_of_week",
    "is_weekend",
    "is_peak_hour",
    "zone_demand_index",
    "supply_demand_ratio",
    "weather_severity",
    "is_airport_trip",
]

TARGET_COLUMN = "fare_usd"

PEAK_HOURS = {8, 9, 10, 17, 18, 19, 20, 21}

FEATURE_LABELS: dict[str, str] = {
    "distance_km": "Trip Distance (km)",
    "duration_min": "Traffic-Adjusted Duration (min)",
    "hour_of_day": "Hour of Day",
    "day_of_week": "Day of Week",
    "is_weekend": "Weekend Pattern",
    "is_peak_hour": "Rush Hour Window",
    "zone_demand_index": "Zone Demand Intensity",
    "supply_demand_ratio": "Driver Supply / Demand Ratio",
    "weather_severity": "Weather Impact",
    "is_airport_trip": "Airport Corridor Fee",
}


@dataclass(frozen=True)
class VehicleTierSpec:
    """Pricing calibration specification per vehicle category in Bengaluru INR."""

    code: str
    display_name: str
    base_inr: float
    per_km_inr: float
    per_min_inr: float
    min_fare_inr: float
    capacity: int
    eta_offset_min: int


VEHICLE_TIERS: dict[str, VehicleTierSpec] = {
    "auto": VehicleTierSpec(
        code="auto",
        display_name="Uber Auto",
        base_inr=30.0,
        per_km_inr=13.0,
        per_min_inr=1.5,
        min_fare_inr=45.0,
        capacity=3,
        eta_offset_min=0,
    ),
    "mini": VehicleTierSpec(
        code="mini",
        display_name="Uber Go (Mini)",
        base_inr=50.0,
        per_km_inr=16.5,
        per_min_inr=2.0,
        min_fare_inr=75.0,
        capacity=4,
        eta_offset_min=1,
    ),
    "sedan": VehicleTierSpec(
        code="sedan",
        display_name="Uber Premier (Sedan)",
        base_inr=75.0,
        per_km_inr=21.0,
        per_min_inr=2.5,
        min_fare_inr=110.0,
        capacity=4,
        eta_offset_min=2,
    ),
    "xl": VehicleTierSpec(
        code="xl",
        display_name="Uber XL (SUV)",
        base_inr=110.0,
        per_km_inr=27.0,
        per_min_inr=3.2,
        min_fare_inr=160.0,
        capacity=6,
        eta_offset_min=3,
    ),
}


def build_feature_row(
    *,
    distance_km: float,
    duration_min: float,
    hour_of_day: int,
    day_of_week: int,
    zone_demand_index: float,
    supply_demand_ratio: float,
    weather_severity: float = 0.0,
    is_airport_trip: bool = False,
) -> dict[str, float]:
    """Construct a validated single-row feature dictionary for model inference."""
    hour = int(hour_of_day) % 24
    dow = int(day_of_week) % 7
    return {
        "distance_km": max(0.3, float(distance_km)),
        "duration_min": max(2.0, float(duration_min)),
        "hour_of_day": float(hour),
        "day_of_week": float(dow),
        "is_weekend": 1.0 if dow >= 5 else 0.0,
        "is_peak_hour": 1.0 if hour in PEAK_HOURS else 0.0,
        "zone_demand_index": float(np.clip(zone_demand_index, 0.4, 4.0)),
        "supply_demand_ratio": float(np.clip(supply_demand_ratio, 0.15, 3.0)),
        "weather_severity": float(np.clip(weather_severity, 0.0, 1.0)),
        "is_airport_trip": 1.0 if is_airport_trip else 0.0,
    }


def prepare_feature_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Validate and order feature columns consistently for training and drift checks."""
    missing = [col for col in MODEL_FEATURES if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required feature columns: {missing}")
    ordered = df[MODEL_FEATURES].copy()
    for col in MODEL_FEATURES:
        ordered[col] = pd.to_numeric(ordered[col], errors="coerce")
    return ordered.dropna()


def compute_dynamic_surge_multiplier(
    *,
    zone_demand_index: float,
    supply_demand_ratio: float,
    weather_severity: float,
    is_peak_hour: bool,
    ml_demand_pressure: float = 0.0,
) -> float:
    """Compute bounded dynamic surge multiplier (1.00x to 2.80x) from live market state."""
    scarcity = max(0.0, (1.15 - supply_demand_ratio)) * 0.75
    demand_lift = max(0.0, (zone_demand_index - 1.0)) * 0.30
    weather_lift = max(0.0, weather_severity) * 0.35
    peak_lift = 0.12 if is_peak_hour else 0.0
    ml_lift = max(0.0, min(0.25, ml_demand_pressure))
    raw_multiplier = 1.0 + scarcity + demand_lift + weather_lift + peak_lift + ml_lift
    return round(float(np.clip(raw_multiplier, 1.0, 2.8)), 2)


def summarize_feature_contributions(
    contribs: list[float] | np.ndarray,
) -> list[dict[str, Any]]:
    """Convert raw XGBoost pred_contribs vector into sorted human-readable drivers."""
    feature_scores: list[dict[str, Any]] = []
    for idx, feat in enumerate(MODEL_FEATURES):
        val = float(contribs[idx])
        feature_scores.append(
            {
                "feature": feat,
                "label": FEATURE_LABELS[feat],
                "contribution": round(val, 4),
                "direction": "up" if val >= 0 else "down",
            }
        )
    feature_scores.sort(key=lambda item: abs(item["contribution"]), reverse=True)
    return feature_scores
