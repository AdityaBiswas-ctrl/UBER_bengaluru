"""Ride booking, spatial driver dispatch, and OOP state-machine lifecycle routes."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.core.auth import get_current_user
from backend.app.core.database import get_db
from backend.app.models.domain import DriverProfile, Ride, User, ZoneState
from backend.app.schemas.api import (
    CreateRideRequest,
    DriverOut,
    RideOut,
    RideTransitionRequest,
)
from backend.app.services.bengaluru_zones import find_nearest_zone
from backend.app.services.kafka_pipeline import event_pipeline
from backend.app.services.matching import SpatialGridIndex, compute_grid_cell
from backend.app.services.pricing_service import pricing_service
from backend.app.services.ride_state import InvalidRideTransitionError, RideStateMachine, RideStatus
from backend.app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/rides", tags=["rides"])


def driver_to_out(db: Session, driver: DriverProfile) -> DriverOut:
    user = db.get(User, driver.user_id)
    return DriverOut(
        id=driver.id,
        user_id=driver.user_id,
        name=user.name if user else f"Driver #{driver.id}",
        vehicle_type=driver.vehicle_type,
        vehicle_number=driver.vehicle_number,
        rating=driver.rating,
        is_available=driver.is_available,
        current_lat=driver.current_lat,
        current_lng=driver.current_lng,
        grid_cell=driver.grid_cell,
        zone_code=driver.zone_code,
    )


def ride_to_out(db: Session, ride: Ride) -> RideOut:
    drv_out = None
    if ride.driver_id is not None:
        drv = db.get(DriverProfile, ride.driver_id)
        if drv is not None:
            drv_out = driver_to_out(db, drv)
    return RideOut(
        id=ride.id,
        rider_id=ride.rider_id,
        driver_id=ride.driver_id,
        driver=drv_out,
        vehicle_type=ride.vehicle_type,
        pickup_zone_code=ride.pickup_zone_code,
        dropoff_zone_code=ride.dropoff_zone_code,
        pickup_label=ride.pickup_label,
        dropoff_label=ride.dropoff_label,
        pickup_lat=ride.pickup_lat,
        pickup_lng=ride.pickup_lng,
        dropoff_lat=ride.dropoff_lat,
        dropoff_lng=ride.dropoff_lng,
        distance_km=ride.distance_km,
        duration_min=ride.duration_min,
        base_fare_inr=ride.base_fare_inr,
        surge_multiplier=ride.surge_multiplier,
        final_fare_inr=ride.final_fare_inr,
        model_raw_usd=ride.model_raw_usd,
        status=ride.status,
        created_at=ride.created_at,
        updated_at=ride.updated_at,
        completed_at=ride.completed_at,
    )


def _sync_zone_driver_counts(db: Session) -> None:
    drivers = db.query(DriverProfile).filter(DriverProfile.is_available.is_(True)).all()
    counts: dict[str, int] = {}
    for d in drivers:
        counts[d.zone_code] = counts.get(d.zone_code, 0) + 1
    for z in db.query(ZoneState).all():
        z.active_driver_count = max(1, counts.get(z.code, 0) + 5)
        db.add(z)


@router.get("", response_model=list[RideOut])
def list_rides(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Ride).order_by(Ride.id.desc())
    if current_user.role == "rider":
        rides = query.filter(Ride.rider_id == current_user.id).limit(30).all()
    elif current_user.role == "driver":
        drv = db.query(DriverProfile).filter(DriverProfile.user_id == current_user.id).first()
        if drv:
            rides = (
                query.filter((Ride.driver_id == drv.id) | (Ride.status == RideStatus.REQUESTED.value))
                .limit(30)
                .all()
            )
        else:
            rides = query.filter(Ride.status == RideStatus.REQUESTED.value).limit(30).all()
    else:
        rides = query.limit(50).all()
    return [ride_to_out(db, r) for r in rides]


@router.post("", response_model=RideOut, status_code=status.HTTP_201_CREATED)
async def create_ride(
    payload: CreateRideRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    quote_data = pricing_service.quote(
        db,
        pickup_lat=payload.pickup_lat,
        pickup_lng=payload.pickup_lng,
        dropoff_lat=payload.dropoff_lat,
        dropoff_lng=payload.dropoff_lng,
        weather_override=payload.weather_severity,
    )
    tier_quote = next(
        t for t in quote_data["tiers"] if t["vehicle_type"] == payload.vehicle_type
    )
    pickup_zone: ZoneState = quote_data["pickup_zone"]
    dropoff_zone: ZoneState = quote_data["dropoff_zone"]

    # Increment zone live demand
    pickup_zone.active_demand_count += 1
    db.add(pickup_zone)

    # Spatial grid + min-heap nearest available driver matching
    available_drivers = db.query(DriverProfile).filter(DriverProfile.is_available.is_(True)).all()
    spatial_index = SpatialGridIndex()
    spatial_index.rebuild(available_drivers)

    matches = spatial_index.find_nearest(
        payload.pickup_lat,
        payload.pickup_lng,
        vehicle_type=payload.vehicle_type,
        limit=1,
    )
    if not matches:
        matches = spatial_index.find_nearest(payload.pickup_lat, payload.pickup_lng, limit=1)

    assigned_driver_id: int | None = None
    initial_status = RideStatus.REQUESTED.value
    if matches:
        matched_drv = db.get(DriverProfile, matches[0].driver_id)
        if matched_drv is not None:
            matched_drv.is_available = False
            assigned_driver_id = matched_drv.id
            initial_status = RideStatus.MATCHED.value
            db.add(matched_drv)

    ride = Ride(
        rider_id=current_user.id,
        driver_id=assigned_driver_id,
        vehicle_type=payload.vehicle_type,
        pickup_zone_code=pickup_zone.code,
        dropoff_zone_code=dropoff_zone.code,
        pickup_label=payload.pickup_label,
        dropoff_label=payload.dropoff_label,
        pickup_lat=payload.pickup_lat,
        pickup_lng=payload.pickup_lng,
        dropoff_lat=payload.dropoff_lat,
        dropoff_lng=payload.dropoff_lng,
        distance_km=quote_data["distance_km"],
        duration_min=quote_data["duration_min"],
        base_fare_inr=tier_quote["base_fare_inr"],
        surge_multiplier=tier_quote["surge_multiplier"],
        final_fare_inr=tier_quote["final_fare_inr"],
        model_raw_usd=quote_data["model_raw_usd"],
        status=initial_status,
    )
    db.add(ride)
    _sync_zone_driver_counts(db)
    db.commit()
    db.refresh(ride)

    out = ride_to_out(db, ride)
    await event_pipeline.publish(
        "uber.ride.requested",
        {
            "ride_id": ride.id,
            "zone_code": pickup_zone.code,
            "vehicle_type": ride.vehicle_type,
            "surge_multiplier": ride.surge_multiplier,
            "final_fare_inr": ride.final_fare_inr,
        },
    )
    await ws_manager.broadcast("ride_updated", out.model_dump(mode="json"))
    await ws_manager.broadcast(
        "zone_surge_updated",
        {
            "code": pickup_zone.code,
            "surge_multiplier": pickup_zone.surge_multiplier,
            "active_demand_count": pickup_zone.active_demand_count,
            "active_driver_count": pickup_zone.active_driver_count,
        },
    )
    return out


@router.post("/{ride_id}/transition", response_model=RideOut)
async def transition_ride(
    ride_id: int,
    payload: RideTransitionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = db.get(Ride, ride_id)
    if ride is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")

    if current_user.role == "rider" and ride.rider_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your ride")
    if current_user.role == "rider" and payload.target_status != RideStatus.CANCELLED.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Riders may only cancel their own rides",
        )

    try:
        new_status = RideStateMachine.transition(ride.status, payload.target_status)
    except InvalidRideTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    # If a driver accepts an unassigned REQUESTED ride, attach their profile
    if new_status == RideStatus.MATCHED and ride.driver_id is None:
        drv = db.query(DriverProfile).filter(DriverProfile.user_id == current_user.id).first()
        if drv is not None:
            ride.driver_id = drv.id
            drv.is_available = False
            db.add(drv)

    ride.status = new_status.value

    if new_status in {RideStatus.COMPLETED, RideStatus.CANCELLED}:
        if new_status == RideStatus.COMPLETED:
            ride.completed_at = datetime.now(timezone.utc)
        if ride.driver_id is not None:
            drv = db.get(DriverProfile, ride.driver_id)
            if drv is not None:
                drv.is_available = True
                if new_status == RideStatus.COMPLETED:
                    drv.current_lat = ride.dropoff_lat
                    drv.current_lng = ride.dropoff_lng
                    drv.grid_cell = compute_grid_cell(ride.dropoff_lat, ride.dropoff_lng)
                    drv.zone_code = find_nearest_zone(ride.dropoff_lat, ride.dropoff_lng).code
                db.add(drv)

        pickup_zone = db.get(ZoneState, ride.pickup_zone_code)
        if pickup_zone is not None:
            pickup_zone.active_demand_count = max(4, pickup_zone.active_demand_count - 1)
            db.add(pickup_zone)

    _sync_zone_driver_counts(db)
    db.add(ride)
    db.commit()
    db.refresh(ride)

    out = ride_to_out(db, ride)
    if new_status == RideStatus.COMPLETED:
        await event_pipeline.publish(
            "uber.ride.completed",
            {
                "ride_id": ride.id,
                "zone_code": ride.pickup_zone_code,
                "dropoff_zone_code": ride.dropoff_zone_code,
                "final_fare_inr": ride.final_fare_inr,
                "distance_km": ride.distance_km,
            },
        )

    await ws_manager.broadcast("ride_updated", out.model_dump(mode="json"))
    return out
