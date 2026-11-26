"""Tests for XGBoost pricing inference, surge stress simulation, MLflow metadata, and Evidently drift."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_pricing_quote_returns_bengaluru_tiers_and_xgb_contributions(client: TestClient):
    res = client.post(
        "/api/pricing/quote",
        json={
            "pickup_lat": 12.9352,
            "pickup_lng": 77.6245,
            "dropoff_lat": 13.1986,
            "dropoff_lng": 77.7066,
            "hour_of_day": 18,
            "weather_severity": 0.4,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["pickup_zone"]["code"] == "BLR-KOR"
    assert body["dropoff_zone"]["code"] == "BLR-KIA"
    assert body["is_airport_trip"] is True
    assert 1.0 <= body["surge_multiplier"] <= 2.8
    assert len(body["tiers"]) == 4
    tier_codes = {t["vehicle_type"] for t in body["tiers"]}
    assert tier_codes == {"auto", "mini", "sedan", "xl"}
    assert len(body["feature_contributions"]) > 0


def test_ops_surge_simulation_and_evidently_drift_detection(client: TestClient):
    zones_before = {z["code"]: z for z in client.get("/api/zones").json()}
    silk_before = zones_before["BLR-SLK"]["surge_multiplier"]

    sim = client.post(
        "/api/ops/simulate-surge",
        json={"zone_code": "BLR-SLK", "demand_delta": 25, "weather_severity": 0.9},
    )
    assert sim.status_code == 200
    assert sim.json()["surge_multiplier"] >= silk_before

    # Run Evidently drift evaluation with shifted monsoon/peak sample
    drift_res = client.post(
        "/api/ops/drift/run", json={"inject_shift": True, "sample_size": 120}
    )
    assert drift_res.status_code == 200
    drift = drift_res.json()
    assert drift["dataset_drifted"] is True
    assert drift["drift_share"] > 0.0
    assert len(drift["drifted_columns"]) >= 1
    assert "Evidently AI" in drift["summary_text"]

    html_res = client.get("/api/ops/drift/html")
    assert html_res.status_code == 200
    assert "<html" in html_res.text.lower()

    overview = client.get("/api/ops/overview").json()
    assert overview["mlflow"]["best_model"]["rmse"] > 0
    assert len(overview["mlflow"]["runs"]) == 4
