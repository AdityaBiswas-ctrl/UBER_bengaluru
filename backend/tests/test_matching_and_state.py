"""Unit tests for spatial grid matching, sliding window demand, and OOP ride state machine."""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from backend.app.services.matching import (
    SlidingWindowDemandTracker,
    SpatialGridIndex,
    compute_grid_cell,
)
from backend.app.services.ride_state import (
    InvalidRideTransitionError,
    RideStateMachine,
    RideStatus,
)


@dataclass
class FakeDriver:
    id: int
    user_id: int
    vehicle_type: str
    vehicle_number: str
    rating: float
    is_available: bool
    current_lat: float
    current_lng: float
    zone_code: str


def test_spatial_grid_index_selects_nearest_available_driver():
    drivers = [
        FakeDriver(1, 10, "mini", "KA-01-A", 4.9, True, 12.9850, 77.7365, "BLR-WFD"),  # Far (Whitefield)
        FakeDriver(2, 11, "mini", "KA-01-B", 4.7, False, 12.9355, 77.6248, "BLR-KOR"),  # Unavailable
        FakeDriver(3, 12, "mini", "KA-01-C", 4.85, True, 12.9370, 77.6260, "BLR-KOR"),  # Across 77.625 cell boundary, closest
        FakeDriver(4, 13, "sedan", "KA-01-D", 4.95, True, 12.9353, 77.6246, "BLR-KOR"),  # Wrong tier
        FakeDriver(5, 14, "mini", "KA-01-E", 4.80, True, 12.9260, 77.6020, "BLR-KOR"),  # Same cell as pickup, farther
    ]
    index = SpatialGridIndex()
    index.rebuild(drivers)

    matches = index.find_nearest(12.9352, 77.6245, vehicle_type="mini", limit=3)
    assert len(matches) == 3
    assert [m.driver_id for m in matches] == [3, 5, 1]
    assert matches[0].distance_km < matches[1].distance_km < matches[2].distance_km
    assert compute_grid_cell(12.9352, 77.6245) == compute_grid_cell(12.9360, 77.6240)


def test_sliding_window_demand_evicts_expired_events():
    tracker = SlidingWindowDemandTracker(window_seconds=60)
    tracker.record_demand("BLR-SLK", count=3, now=100.0)
    tracker.record_demand("BLR-SLK", count=2, now=130.0)
    assert tracker.active_events("BLR-SLK", now=140.0) == 5
    # At t=165, events from t=100 have expired (165 - 60 = 105)
    assert tracker.active_events("BLR-SLK", now=165.0) == 2
    # At t=200, all events expired
    assert tracker.active_events("BLR-SLK", now=200.0) == 0


def test_ride_state_machine_enforces_valid_transitions():
    s = RideStateMachine.transition("REQUESTED", "MATCHED")
    assert s == RideStatus.MATCHED
    s = RideStateMachine.transition(s.value, "ARRIVING")
    assert s == RideStatus.ARRIVING
    s = RideStateMachine.transition(s.value, "IN_PROGRESS")
    assert s == RideStatus.IN_PROGRESS
    s = RideStateMachine.transition(s.value, "COMPLETED")
    assert s == RideStatus.COMPLETED

    with pytest.raises(InvalidRideTransitionError):
        RideStateMachine.transition("REQUESTED", "COMPLETED")

    with pytest.raises(InvalidRideTransitionError):
        RideStateMachine.transition("COMPLETED", "CANCELLED")
