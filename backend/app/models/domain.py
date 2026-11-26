"""SQLAlchemy ORM models for riders, drivers, Bengaluru zones, rides, and MLOps logs."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """Platform user supporting rider, driver, and admin roles."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(24), default="rider", index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    driver_profile: Mapped[DriverProfile | None] = relationship(
        back_populates="user", uselist=False
    )


class DriverProfile(Base):
    """Active driver profile with live GPS coordinates and spatial grid cell."""

    __tablename__ = "driver_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(24), default="mini", index=True, nullable=False)
    vehicle_number: Mapped[str] = mapped_column(String(32), nullable=False)
    rating: Mapped[float] = mapped_column(Float, default=4.85, nullable=False)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    current_lat: Mapped[float] = mapped_column(Float, nullable=False)
    current_lng: Mapped[float] = mapped_column(Float, nullable=False)
    grid_cell: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    zone_code: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user: Mapped[User] = relationship(back_populates="driver_profile")


class ZoneState(Base):
    """Real-time supply/demand and dynamic surge state per Bengaluru zone."""

    __tablename__ = "zone_states"

    code: Mapped[str] = mapped_column(String(24), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    radius_km: Mapped[float] = mapped_column(Float, default=3.0, nullable=False)
    is_airport: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    congestion_factor: Mapped[float] = mapped_column(Float, default=1.2, nullable=False)
    base_demand_index: Mapped[float] = mapped_column(Float, default=1.2, nullable=False)
    active_demand_count: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    active_driver_count: Mapped[int] = mapped_column(Integer, default=12, nullable=False)
    weather_severity: Mapped[float] = mapped_column(Float, default=0.1, nullable=False)
    surge_multiplier: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    description: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Ride(Base):
    """Ride lifecycle record with priced fare breakdown and assigned driver."""

    __tablename__ = "rides"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rider_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("driver_profiles.id"), index=True, nullable=True)
    vehicle_type: Mapped[str] = mapped_column(String(24), nullable=False)
    pickup_zone_code: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    dropoff_zone_code: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    pickup_label: Mapped[str] = mapped_column(String(120), nullable=False)
    dropoff_label: Mapped[str] = mapped_column(String(120), nullable=False)
    pickup_lat: Mapped[float] = mapped_column(Float, nullable=False)
    pickup_lng: Mapped[float] = mapped_column(Float, nullable=False)
    dropoff_lat: Mapped[float] = mapped_column(Float, nullable=False)
    dropoff_lng: Mapped[float] = mapped_column(Float, nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    duration_min: Mapped[float] = mapped_column(Float, nullable=False)
    base_fare_inr: Mapped[float] = mapped_column(Float, nullable=False)
    surge_multiplier: Mapped[float] = mapped_column(Float, nullable=False)
    final_fare_inr: Mapped[float] = mapped_column(Float, nullable=False)
    model_raw_usd: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="REQUESTED", index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PricingPredictionLog(Base):
    """Feature and prediction telemetry persisted for Evidently AI drift analysis."""

    __tablename__ = "pricing_prediction_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zone_code: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(24), nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    duration_min: Mapped[float] = mapped_column(Float, nullable=False)
    hour_of_day: Mapped[int] = mapped_column(Integer, nullable=False)
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)
    is_weekend: Mapped[int] = mapped_column(Integer, nullable=False)
    is_peak_hour: Mapped[int] = mapped_column(Integer, nullable=False)
    zone_demand_index: Mapped[float] = mapped_column(Float, nullable=False)
    supply_demand_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    weather_severity: Mapped[float] = mapped_column(Float, nullable=False)
    is_airport_trip: Mapped[int] = mapped_column(Integer, nullable=False)
    predicted_fare_usd: Mapped[float] = mapped_column(Float, nullable=False)
    surge_multiplier: Mapped[float] = mapped_column(Float, nullable=False)
    final_fare_inr: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DriftReportRecord(Base):
    """Persisted Evidently AI drift check summaries."""

    __tablename__ = "drift_report_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_drifted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    drift_share: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    drifted_columns_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    sample_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    report_html_path: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
