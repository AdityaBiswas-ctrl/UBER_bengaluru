"""Bengaluru zone definitions, coordinate helpers, and realistic route utilities."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class BengaluruZoneSpec:
    """Static metadata for a Bengaluru ride-hailing dispatch zone."""

    code: str
    name: str
    lat: float
    lng: float
    radius_km: float
    base_demand_index: float
    is_airport: bool = False
    congestion_factor: float = 1.0
    description: str = ""


BENGALURU_CENTER = (12.9716, 77.5946)

BENGALURU_ZONES: list[BengaluruZoneSpec] = [
    BengaluruZoneSpec(
        code="BLR-KOR",
        name="Koramangala 4th Block",
        lat=12.9352,
        lng=77.6245,
        radius_km=2.8,
        base_demand_index=1.35,
        congestion_factor=1.22,
        description="Startup, dining, and high evening ride density hub",
    ),
    BengaluruZoneSpec(
        code="BLR-IND",
        name="Indiranagar 100ft Rd",
        lat=12.9784,
        lng=77.6408,
        radius_km=2.6,
        base_demand_index=1.30,
        congestion_factor=1.18,
        description="Metro & nightlife corridor with high evening demand",
    ),
    BengaluruZoneSpec(
        code="BLR-WFD",
        name="Whitefield ITPL",
        lat=12.9850,
        lng=77.7365,
        radius_km=4.2,
        base_demand_index=1.40,
        congestion_factor=1.30,
        description="Major IT corridor with sharp morning & evening peaks",
    ),
    BengaluruZoneSpec(
        code="BLR-MGR",
        name="MG Road / Brigade Rd",
        lat=12.9756,
        lng=77.6066,
        radius_km=2.4,
        base_demand_index=1.25,
        congestion_factor=1.25,
        description="Central Business District & metro interchange",
    ),
    BengaluruZoneSpec(
        code="BLR-ECY",
        name="Electronic City Phase 1",
        lat=12.8452,
        lng=77.6602,
        radius_km=4.0,
        base_demand_index=1.15,
        congestion_factor=1.15,
        description="South Bengaluru tech park campus hub",
    ),
    BengaluruZoneSpec(
        code="BLR-HSR",
        name="HSR Layout Sector 2",
        lat=12.9121,
        lng=77.6446,
        radius_km=2.8,
        base_demand_index=1.20,
        congestion_factor=1.16,
        description="Residential & founder ecosystem hub",
    ),
    BengaluruZoneSpec(
        code="BLR-SLK",
        name="Silk Board Junction",
        lat=12.9177,
        lng=77.6238,
        radius_km=2.2,
        base_demand_index=1.55,
        congestion_factor=1.48,
        description="Outer Ring Road bottleneck with chronic peak congestion",
    ),
    BengaluruZoneSpec(
        code="BLR-HBL",
        name="Hebbal Flyover",
        lat=13.0358,
        lng=77.5970,
        radius_km=3.0,
        base_demand_index=1.18,
        congestion_factor=1.28,
        description="North Bengaluru airport corridor gateway",
    ),
    BengaluruZoneSpec(
        code="BLR-YPR",
        name="Yeshwanthpur Junction",
        lat=13.0285,
        lng=77.5406,
        radius_km=3.0,
        base_demand_index=1.10,
        congestion_factor=1.18,
        description="Major railway terminal & West Bengaluru transit hub",
    ),
    BengaluruZoneSpec(
        code="BLR-KIA",
        name="Kempegowda Intl Airport",
        lat=13.1986,
        lng=77.7066,
        radius_km=5.5,
        base_demand_index=1.45,
        is_airport=True,
        congestion_factor=1.08,
        description="BLR Airport terminal pickup & long-haul corridor",
    ),
]

ZONES_BY_CODE: dict[str, BengaluruZoneSpec] = {z.code: z for z in BENGALURU_ZONES}


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate great-circle distance between two coordinates in kilometers."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def find_nearest_zone(lat: float, lng: float) -> BengaluruZoneSpec:
    """Map arbitrary Bengaluru coordinates to the closest dispatch zone."""
    return min(BENGALURU_ZONES, key=lambda z: haversine_km(lat, lng, z.lat, z.lng))


def estimate_bengaluru_trip(
    pickup_lat: float,
    pickup_lng: float,
    dropoff_lat: float,
    dropoff_lng: float,
    hour_of_day: int,
    weather_severity: float = 0.0,
) -> tuple[float, float, BengaluruZoneSpec, BengaluruZoneSpec]:
    """Estimate road distance (km), traffic-adjusted duration (min), and endpoints."""
    pickup_zone = find_nearest_zone(pickup_lat, pickup_lng)
    dropoff_zone = find_nearest_zone(dropoff_lat, dropoff_lng)
    straight_km = haversine_km(pickup_lat, pickup_lng, dropoff_lat, dropoff_lng)
    # Bengaluru road network circuity multiplier (minimum short hop ~1.2 km)
    road_km = max(1.2, round(straight_km * 1.32, 2))

    # Realistic Bengaluru average speed: slower during peak hours and heavy rain
    base_speed_kmph = 24.0
    if hour_of_day in {8, 9, 10, 17, 18, 19, 20, 21}:
        base_speed_kmph = 15.5
    if pickup_zone.is_airport or dropoff_zone.is_airport:
        base_speed_kmph += 11.0  # Elevated airport expressway

    congestion = (pickup_zone.congestion_factor + dropoff_zone.congestion_factor) / 2.0
    weather_slowdown = 1.0 + (max(0.0, min(1.0, weather_severity)) * 0.35)
    effective_speed = max(9.5, base_speed_kmph / (congestion * weather_slowdown))
    duration_min = max(4.0, round((road_km / effective_speed) * 60.0, 1))
    return road_km, duration_min, pickup_zone, dropoff_zone
