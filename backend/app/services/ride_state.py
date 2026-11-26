"""Finite state machine governing valid Ride lifecycle transitions."""

from __future__ import annotations

from enum import StrEnum


class RideStatus(StrEnum):
    REQUESTED = "REQUESTED"
    MATCHED = "MATCHED"
    ARRIVING = "ARRIVING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class InvalidRideTransitionError(ValueError):
    """Raised when attempting an illegal ride state transition."""


VALID_TRANSITIONS: dict[RideStatus, set[RideStatus]] = {
    RideStatus.REQUESTED: {RideStatus.MATCHED, RideStatus.CANCELLED},
    RideStatus.MATCHED: {RideStatus.ARRIVING, RideStatus.IN_PROGRESS, RideStatus.CANCELLED},
    RideStatus.ARRIVING: {RideStatus.IN_PROGRESS, RideStatus.CANCELLED},
    RideStatus.IN_PROGRESS: {RideStatus.COMPLETED, RideStatus.CANCELLED},
    RideStatus.COMPLETED: set(),
    RideStatus.CANCELLED: set(),
}


class RideStateMachine:
    """Enforces deterministic OOP transitions across the ride lifecycle."""

    @staticmethod
    def transition(current_status: str, target_status: str) -> RideStatus:
        try:
            current = RideStatus(current_status)
            target = RideStatus(target_status)
        except ValueError as exc:
            raise InvalidRideTransitionError(
                f"Unknown ride status transition: {current_status} -> {target_status}"
            ) from exc

        if target not in VALID_TRANSITIONS[current]:
            allowed = sorted(s.value for s in VALID_TRANSITIONS[current])
            raise InvalidRideTransitionError(
                f"Cannot transition ride from {current.value} to {target.value}. Allowed: {allowed}"
            )
        return target
