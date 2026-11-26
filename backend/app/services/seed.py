"""Idempotent database seeding for Bengaluru zones, demo accounts, and drivers."""

from __future__ import annotations

from sqlalchemy.orm import Session

from backend.app.core.auth import hash_password
from backend.app.models.domain import DriverProfile, User, ZoneState
from backend.app.services.bengaluru_zones import BENGALURU_ZONES, ZONES_BY_CODE
from backend.app.services.matching import compute_grid_cell
from ml_pipeline.features import compute_dynamic_surge_multiplier

DEMO_FLEET_SPECS = [
    ("driver@uberblr.dev", "Karthik Gowda", "mini", "KA-01-MN-4821", "BLR-KOR", 0.004, -0.003, 4.92),
    ("driver2@uberblr.dev", "Ramesh Nair", "auto", "KA-03-AU-1190", "BLR-IND", -0.003, 0.004, 4.84),
    ("driver3@uberblr.dev", "Suresh Shetty", "sedan", "KA-05-SD-7742", "BLR-WFD", 0.005, -0.005, 4.95),
    ("driver4@uberblr.dev", "Vikram Hegde", "xl", "KA-02-XL-9034", "BLR-KIA", -0.004, 0.003, 4.89),
    ("driver5@uberblr.dev", "Manjunath R", "mini", "KA-04-MN-2287", "BLR-MGR", 0.002, 0.002, 4.81),
    ("driver6@uberblr.dev", "Arun Prasad", "auto", "KA-01-AU-5501", "BLR-HSR", -0.003, -0.002, 4.78),
    ("driver7@uberblr.dev", "Deepak Kulkarni", "sedan", "KA-51-SD-3412", "BLR-ECY", 0.004, 0.004, 4.91),
    ("driver8@uberblr.dev", "Prakash Bhat", "mini", "KA-03-MN-6180", "BLR-SLK", -0.002, 0.003, 4.86),
    ("driver9@uberblr.dev", "Naveen Kumar", "xl", "KA-04-XL-8123", "BLR-HBL", 0.003, -0.002, 4.90),
    ("driver10@uberblr.dev", "Sanjay Rao", "mini", "KA-02-MN-3905", "BLR-YPR", -0.004, 0.001, 4.83),
    ("driver11@uberblr.dev", "Mahesh Babu", "auto", "KA-05-AU-7719", "BLR-KOR", -0.005, 0.002, 4.87),
    ("driver12@uberblr.dev", "Chetan Joshi", "sedan", "KA-01-SD-6429", "BLR-IND", 0.004, -0.004, 4.94),
]


def seed_initial_data(db: Session) -> None:
    """Ensure Bengaluru zones, demo role users, and driver fleet exist."""
    for zone_spec in BENGALURU_ZONES:
        existing = db.get(ZoneState, zone_spec.code)
        if existing is None:
            initial_demand = int(round(10 * zone_spec.base_demand_index))
            initial_drivers = 11 if zone_spec.code not in {"BLR-SLK", "BLR-KIA"} else 7
            ratio = initial_drivers / max(1, initial_demand)
            surge = compute_dynamic_surge_multiplier(
                zone_demand_index=zone_spec.base_demand_index,
                supply_demand_ratio=ratio,
                weather_severity=0.1,
                is_peak_hour=False,
            )
            db.add(
                ZoneState(
                    code=zone_spec.code,
                    name=zone_spec.name,
                    lat=zone_spec.lat,
                    lng=zone_spec.lng,
                    radius_km=zone_spec.radius_km,
                    is_airport=zone_spec.is_airport,
                    congestion_factor=zone_spec.congestion_factor,
                    base_demand_index=zone_spec.base_demand_index,
                    active_demand_count=initial_demand,
                    active_driver_count=initial_drivers,
                    weather_severity=0.1,
                    surge_multiplier=surge,
                    description=zone_spec.description,
                )
            )

    demo_accounts = [
        ("rider@uberblr.dev", "Aditya Rider", "Rider@123", "rider"),
        ("ops@uberblr.dev", "MLOps Ops Lead", "Ops@123", "admin"),
    ]
    for email, name, pwd, role in demo_accounts:
        if db.query(User).filter(User.email == email).first() is None:
            db.add(
                User(
                    email=email,
                    name=name,
                    hashed_password=hash_password(pwd),
                    role=role,
                )
            )
    db.flush()

    for email, name, vtype, plate, zcode, dlat, dlng, rating in DEMO_FLEET_SPECS:
        user = db.query(User).filter(User.email == email).first()
        if user is None:
            user = User(
                email=email,
                name=name,
                hashed_password=hash_password("Driver@123"),
                role="driver",
            )
            db.add(user)
            db.flush()

        if db.query(DriverProfile).filter(DriverProfile.user_id == user.id).first() is None:
            zone = ZONES_BY_CODE[zcode]
            lat = round(zone.lat + dlat, 6)
            lng = round(zone.lng + dlng, 6)
            db.add(
                DriverProfile(
                    user_id=user.id,
                    vehicle_type=vtype,
                    vehicle_number=plate,
                    rating=rating,
                    is_available=True,
                    current_lat=lat,
                    current_lng=lng,
                    grid_cell=compute_grid_cell(lat, lng),
                    zone_code=zcode,
                )
            )

    db.commit()
