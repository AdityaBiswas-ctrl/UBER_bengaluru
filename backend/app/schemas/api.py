"""Pydantic v2 API request and response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    email: str = Field(min_length=4, max_length=160)
    name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    role: str = Field(default="rider", pattern="^(rider|driver|admin)$")


class LoginRequest(BaseModel):
    email: str
    password: str


class DemoLoginRequest(BaseModel):
    role: str = Field(pattern="^(rider|driver|admin)$")


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ZoneOut(BaseModel):
    code: str
    name: str
    lat: float
    lng: float
    radius_km: float
    is_airport: bool
    congestion_factor: float
    base_demand_index: float
    active_demand_count: int
    active_driver_count: int
    weather_severity: float
    surge_multiplier: float
    description: str


class QuoteRequest(BaseModel):
    pickup_lat: float
    pickup_lng: float
    dropoff_lat: float
    dropoff_lng: float
    hour_of_day: int | None = Field(default=None, ge=0, le=23)
    weather_severity: float | None = Field(default=None, ge=0.0, le=1.0)


class FeatureContributionOut(BaseModel):
    feature: str
    label: str
    contribution: float
    direction: str


class TierQuoteOut(BaseModel):
    vehicle_type: str
    display_name: str
    capacity: int
    base_fare_inr: float
    surge_multiplier: float
    final_fare_inr: float
    eta_min: int
    nearest_driver_km: float | None
    available_drivers_nearby: int


class QuoteResponse(BaseModel):
    pickup_zone: ZoneOut
    dropoff_zone: ZoneOut
    distance_km: float
    duration_min: float
    surge_multiplier: float
    model_raw_usd: float
    supply_demand_ratio: float
    zone_demand_index: float
    weather_severity: float
    is_peak_hour: bool
    is_airport_trip: bool
    tiers: list[TierQuoteOut]
    feature_contributions: list[FeatureContributionOut]


class CreateRideRequest(BaseModel):
    pickup_lat: float
    pickup_lng: float
    dropoff_lat: float
    dropoff_lng: float
    pickup_label: str = Field(default="Pickup Pin", max_length=120)
    dropoff_label: str = Field(default="Dropoff Pin", max_length=120)
    vehicle_type: str = Field(default="mini", pattern="^(auto|mini|sedan|xl)$")
    weather_severity: float | None = Field(default=None, ge=0.0, le=1.0)


class RideTransitionRequest(BaseModel):
    target_status: str = Field(
        pattern="^(MATCHED|ARRIVING|IN_PROGRESS|COMPLETED|CANCELLED)$"
    )


class DriverOut(BaseModel):
    id: int
    user_id: int
    name: str
    vehicle_type: str
    vehicle_number: str
    rating: float
    is_available: bool
    current_lat: float
    current_lng: float
    grid_cell: str
    zone_code: str


class RideOut(BaseModel):
    id: int
    rider_id: int
    driver_id: int | None
    driver: DriverOut | None
    vehicle_type: str
    pickup_zone_code: str
    dropoff_zone_code: str
    pickup_label: str
    dropoff_label: str
    pickup_lat: float
    pickup_lng: float
    dropoff_lat: float
    dropoff_lng: float
    distance_km: float
    duration_min: float
    base_fare_inr: float
    surge_multiplier: float
    final_fare_inr: float
    model_raw_usd: float
    status: str
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class DriverLocationUpdate(BaseModel):
    lat: float
    lng: float


class DriverAvailabilityUpdate(BaseModel):
    is_available: bool


class SurgeSimulationRequest(BaseModel):
    zone_code: str
    demand_delta: int = Field(default=12, ge=-20, le=80)
    weather_severity: float | None = Field(default=None, ge=0.0, le=1.0)


class DriftRunRequest(BaseModel):
    inject_shift: bool = False
    sample_size: int = Field(default=250, ge=30, le=2000)


class DriftReportOut(BaseModel):
    id: int | None = None
    dataset_drifted: bool
    drift_share: float
    drifted_columns: list[str]
    column_details: list[dict[str, Any]] = []
    sample_size: int
    summary_text: str
    created_at: datetime | None = None


class CopilotAskRequest(BaseModel):
    prompt: str = Field(min_length=2, max_length=1000)
    pickup_zone_code: str | None = None
    dropoff_zone_code: str | None = None
    vehicle_type: str | None = Field(default=None, pattern="^(auto|mini|sedan|xl)$")


class CopilotAskResponse(BaseModel):
    answer: str
    provider_used: str
    parsed_intent: dict[str, Any]
    suggested_quote: QuoteResponse | None = None
