"""Driver fleet, telemetry, and live GPS location endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.api.rides import _sync_zone_driver_counts, driver_to_out, ride_to_out
from backend.app.core.auth import require_role
from backend.app.core.database import get_db
from backend.app.models.domain import DriverProfile, Ride, User
from backend.app.schemas.api import (
    DriverAvailabilityUpdate,
    DriverLocationUpdate,
    DriverOut,
    RideOut,
)
from backend.app.services.bengaluru_zones import find_nearest_zone
from backend.app.services.kafka_pipeline import event_pipeline
from backend.app.services.matching import compute_grid_cell
from backend.app.services.ride_state import RideStatus
from backend.app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/drivers", tags=["drivers"])


def _resolve_driver_profile(db: Session, current_user: User) -> DriverProfile:
    drv = db.query(DriverProfile).filter(DriverProfile.user_id == current_user.id).first()
    if drv is None and current_user.role == "admin":
        drv = db.query(DriverProfile).order_by(DriverProfile.id.asc()).first()
    if drv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Driver profile not found for this account",
        )
    return drv


@router.get("", response_model=list[DriverOut])
def list_drivers(db: Session = Depends(get_db)):
    drivers = db.query(DriverProfile).order_by(DriverProfile.id.asc()).all()
    return [driver_to_out(db, d) for d in drivers]


@router.get("/me")
def my_driver_workspace(
    current_user: User = Depends(require_role("driver", "admin")),
    db: Session = Depends(get_db),
):
    drv = _resolve_driver_profile(db, current_user)
    active_ride = (
        db.query(Ride)
        .filter(
            Ride.driver_id == drv.id,
            Ride.status.in_(
                [
                    RideStatus.MATCHED.value,
                    RideStatus.ARRIVING.value,
                    RideStatus.IN_PROGRESS.value,
                ]
            ),
        )
        .order_by(Ride.id.desc())
        .first()
    )
    pending_rides = (
        db.query(Ride)
        .filter(Ride.status == RideStatus.REQUESTED.value)
        .order_by(Ride.id.desc())
        .limit(10)
        .all()
    )
    recent_completed = (
        db.query(Ride)
        .filter(Ride.driver_id == drv.id, Ride.status == RideStatus.COMPLETED.value)
        .order_by(Ride.id.desc())
        .limit(10)
        .all()
    )
    return {
        "driver": driver_to_out(db, drv),
        "active_ride": ride_to_out(db, active_ride) if active_ride else None,
        "pending_rides": [ride_to_out(db, r) for r in pending_rides],
        "recent_completed": [ride_to_out(db, r) for r in recent_completed],
        "today_earnings_inr": round(sum(r.final_fare_inr for r in recent_completed), 2),
    }


@router.patch("/me/location", response_model=DriverOut)
async def update_my_location(
    payload: DriverLocationUpdate,
    current_user: User = Depends(require_role("driver", "admin")),
    db: Session = Depends(get_db),
):
    drv = _resolve_driver_profile(db, current_user)
    drv.current_lat = payload.lat
    drv.current_lng = payload.lng
    drv.grid_cell = compute_grid_cell(payload.lat, payload.lng)
    drv.zone_code = find_nearest_zone(payload.lat, payload.lng).code
    db.add(drv)
    _sync_zone_driver_counts(db)
    db.commit()
    db.refresh(drv)

    out = driver_to_out(db, drv)
    await event_pipeline.publish(
        "uber.driver.telemetry",
        {
            "driver_id": drv.id,
            "zone_code": drv.zone_code,
            "grid_cell": drv.grid_cell,
            "lat": drv.current_lat,
            "lng": drv.current_lng,
        },
    )
    await ws_manager.broadcast("driver_moved", out.model_dump(mode="json"))
    return out


@router.patch("/me/availability", response_model=DriverOut)
async def update_my_availability(
    payload: DriverAvailabilityUpdate,
    current_user: User = Depends(require_role("driver", "admin")),
    db: Session = Depends(get_db),
):
    drv = _resolve_driver_profile(db, current_user)
    drv.is_available = payload.is_available
    db.add(drv)
    _sync_zone_driver_counts(db)
    db.commit()
    db.refresh(drv)

    out = driver_to_out(db, drv)
    await ws_manager.broadcast("driver_moved", out.model_dump(mode="json"))
    return out


@router.post("/claim-active/{ride_id}", response_model=RideOut)
async def claim_ride_for_demo_driver(
    ride_id: int,
    current_user: User = Depends(require_role("driver", "admin")),
    db: Session = Depends(get_db),
):
    """Allow the logged-in demo driver to take over a matched ride for end-to-end simulation."""
    drv = _resolve_driver_profile(db, current_user)
    ride = db.get(Ride, ride_id)
    if ride is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")

    if ride.driver_id is not None and ride.driver_id != drv.id:
        old_drv = db.get(DriverProfile, ride.driver_id)
        if old_drv:
            old_drv.is_available = True
            db.add(old_drv)

    ride.driver_id = drv.id
    if ride.status == RideStatus.REQUESTED.value:
        ride.status = RideStatus.MATCHED.value
    drv.is_available = False
    db.add(drv)
    db.add(ride)
    _sync_zone_driver_counts(db)
    db.commit()
    db.refresh(ride)

    out = ride_to_out(db, ride)
    await ws_manager.broadcast("ride_updated", out.model_dump(mode="json"))
    return out
