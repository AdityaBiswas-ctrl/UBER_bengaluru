"""DSA spatial grid indexing, min-heap nearest-driver dispatch, and sliding-window demand tracking."""

from __future__ import annotations

import heapq
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Iterable, Protocol

from backend.app.services.bengaluru_zones import haversine_km

GRID_CELL_DEGREES = 0.025  # ~2.7 km grid buckets across Bengaluru


class DriverLike(Protocol):
    id: int
    user_id: int
    vehicle_type: str
    vehicle_number: str
    rating: float
    is_available: bool
    current_lat: float
    current_lng: float
    zone_code: str


@dataclass(frozen=True)
class DriverMatch:
    """Result entry from min-heap nearest-driver spatial search."""

    driver_id: int
    user_id: int
    vehicle_type: str
    vehicle_number: str
    rating: float
    distance_km: float
    eta_min: int
    current_lat: float
    current_lng: float
    zone_code: str


def compute_grid_coords(lat: float, lng: float) -> tuple[int, int]:
    """Discretize continuous GPS coordinates into integer spatial grid coordinates."""
    return int(lat // GRID_CELL_DEGREES), int(lng // GRID_CELL_DEGREES)


def compute_grid_cell(lat: float, lng: float) -> str:
    """Format canonical spatial grid cell key for storage and indexing."""
    gx, gy = compute_grid_coords(lat, lng)
    return f"{gx}:{gy}"


class SpatialGridIndex:
    """Two-dimensional spatial hash index paired with min-heap top-K selection."""

    def __init__(self) -> None:
        self._buckets: dict[tuple[int, int], list[DriverLike]] = defaultdict(list)

    def rebuild(self, drivers: Iterable[DriverLike]) -> None:
        """Index available drivers into spatial grid buckets."""
        self._buckets.clear()
        for driver in drivers:
            if driver.is_available:
                self._buckets[compute_grid_coords(driver.current_lat, driver.current_lng)].append(
                    driver
                )

    def find_nearest(
        self,
        pickup_lat: float,
        pickup_lng: float,
        *,
        vehicle_type: str | None = None,
        limit: int = 3,
        max_ring: int = 16,
    ) -> list[DriverMatch]:
        """Search expanding spatial rings and extract nearest drivers via a min-heap."""
        cx, cy = compute_grid_coords(pickup_lat, pickup_lng)
        heap: list[tuple[float, float, int, DriverLike]] = []
        seen_ids: set[int] = set()

        for ring in range(max_ring + 1):
            for dx in range(-ring, ring + 1):
                for dy in range(-ring, ring + 1):
                    if ring > 0 and abs(dx) < ring and abs(dy) < ring:
                        continue
                    for drv in self._buckets.get((cx + dx, cy + dy), []):
                        if drv.id in seen_ids:
                            continue
                        if vehicle_type and drv.vehicle_type != vehicle_type:
                            continue
                        seen_ids.add(drv.id)
                        dist_km = haversine_km(pickup_lat, pickup_lng, drv.current_lat, drv.current_lng)
                        heapq.heappush(heap, (dist_km, -drv.rating, drv.id, drv))
            if ring >= 1 and len(heap) >= limit:
                break

        matches: list[DriverMatch] = []
        while heap and len(matches) < limit:
            dist_km, _, _, drv = heapq.heappop(heap)
            eta_min = max(2, min(35, round((dist_km / 22.0) * 60.0) + 1))
            matches.append(
                DriverMatch(
                    driver_id=drv.id,
                    user_id=drv.user_id,
                    vehicle_type=drv.vehicle_type,
                    vehicle_number=drv.vehicle_number,
                    rating=round(drv.rating, 2),
                    distance_km=round(dist_km, 2),
                    eta_min=eta_min,
                    current_lat=drv.current_lat,
                    current_lng=drv.current_lng,
                    zone_code=drv.zone_code,
                )
            )
        return matches


class SlidingWindowDemandTracker:
    """Amortized O(1) rolling-window event counter per Bengaluru zone using deque."""

    def __init__(self, window_seconds: int = 300) -> None:
        self.window_seconds = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def _evict_stale(self, zone_code: str, now: float) -> deque[float]:
        q = self._events[zone_code]
        cutoff = now - self.window_seconds
        while q and q[0] < cutoff:
            q.popleft()
        return q

    def record_demand(self, zone_code: str, count: int = 1, now: float | None = None) -> int:
        ts = now if now is not None else time.time()
        q = self._evict_stale(zone_code, ts)
        for _ in range(max(1, count)):
            q.append(ts)
        return len(q)

    def active_events(self, zone_code: str, now: float | None = None) -> int:
        ts = now if now is not None else time.time()
        return len(self._evict_stale(zone_code, ts))

    def snapshot_all(self, now: float | None = None) -> dict[str, int]:
        ts = now if now is not None else time.time()
        return {zone: self.active_events(zone, ts) for zone in list(self._events.keys())}
