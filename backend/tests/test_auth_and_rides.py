"""Integration tests for JWT auth, RBAC guards, driver telemetry, and full ride lifecycle."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_auth_demo_login_and_rbac_enforcement(client: TestClient):
    rider_res = client.post("/api/auth/demo-login", json={"role": "rider"})
    assert rider_res.status_code == 200
    rider_token = rider_res.json()["access_token"]
    assert rider_res.json()["user"]["role"] == "rider"

    # Unauthenticated request rejected
    assert client.get("/api/rides").status_code == 401

    # Rider cannot access driver-only telemetry endpoint
    forbidden = client.get(
        "/api/drivers/me", headers={"Authorization": f"Bearer {rider_token}"}
    )
    assert forbidden.status_code == 403

    # Custom user registration + login works
    reg_res = client.post(
        "/api/auth/register",
        json={
            "email": "test.rider.blr@example.com",
            "name": "Bengaluru Test Rider",
            "password": "StrongPassword123",
            "role": "rider",
        },
    )
    assert reg_res.status_code == 201
    login_res = client.post(
        "/api/auth/login",
        json={"email": "test.rider.blr@example.com", "password": "StrongPassword123"},
    )
    assert login_res.status_code == 200
    assert login_res.json()["user"]["email"] == "test.rider.blr@example.com"


def test_end_to_end_ride_booking_and_driver_completion(client: TestClient):
    rider_token = client.post("/api/auth/demo-login", json={"role": "rider"}).json()["access_token"]
    driver_token = client.post("/api/auth/demo-login", json={"role": "driver"}).json()["access_token"]

    # Book ride from Koramangala to Indiranagar
    book_res = client.post(
        "/api/rides",
        headers={"Authorization": f"Bearer {rider_token}"},
        json={
            "pickup_lat": 12.9352,
            "pickup_lng": 77.6245,
            "dropoff_lat": 12.9784,
            "dropoff_lng": 77.6408,
            "pickup_label": "Koramangala 4th Block",
            "dropoff_label": "Indiranagar 100ft Rd",
            "vehicle_type": "mini",
        },
    )
    assert book_res.status_code == 201
    ride = book_res.json()
    assert ride["status"] == "MATCHED"
    assert ride["driver_id"] is not None
    assert ride["final_fare_inr"] >= ride["base_fare_inr"]

    ride_id = ride["id"]

    # Rider cannot mark ride COMPLETED directly
    bad_role = client.post(
        f"/api/rides/{ride_id}/transition",
        headers={"Authorization": f"Bearer {rider_token}"},
        json={"target_status": "COMPLETED"},
    )
    assert bad_role.status_code == 403

    # Demo driver claims ride (if matched to another fleet driver) and runs lifecycle
    claim = client.post(
        f"/api/drivers/claim-active/{ride_id}",
        headers={"Authorization": f"Bearer {driver_token}"},
    )
    assert claim.status_code == 200

    # Illegal jump MATCHED -> COMPLETED should return 409 Conflict
    invalid_jump = client.post(
        f"/api/rides/{ride_id}/transition",
        headers={"Authorization": f"Bearer {driver_token}"},
        json={"target_status": "COMPLETED"},
    )
    assert invalid_jump.status_code == 409

    for target in ("ARRIVING", "IN_PROGRESS", "COMPLETED"):
        step = client.post(
            f"/api/rides/{ride_id}/transition",
            headers={"Authorization": f"Bearer {driver_token}"},
            json={"target_status": target},
        )
        assert step.status_code == 200
        assert step.json()["status"] == target

    # After completion, driver is available again and located near dropoff
    me = client.get("/api/drivers/me", headers={"Authorization": f"Bearer {driver_token}"}).json()
    assert me["driver"]["is_available"] is True
    assert me["driver"]["zone_code"] == "BLR-IND"
