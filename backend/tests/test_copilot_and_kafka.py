"""Tests for Bengaluru GenAI Copilot NLP parsing and async Kafka/fallback event streaming."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from backend.app.services.genai_copilot import parse_bengaluru_prompt
from backend.app.services.kafka_pipeline import EventStreamPipeline


def test_bengaluru_nlp_parser_and_copilot_endpoint(client: TestClient):
    parsed = parse_bengaluru_prompt(
        "Get me an SUV from Indiranagar to Kempegowda Airport, why is surge high?"
    )
    assert parsed["pickup_zone_code"] == "BLR-IND"
    assert parsed["dropoff_zone_code"] == "BLR-KIA"
    assert parsed["vehicle_type"] == "xl"
    assert parsed["intent"] == "explain_surge"

    res = client.post(
        "/api/copilot/ask",
        json={"prompt": "Cheapest ride from Koramangala to Whitefield ITPL"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["provider_used"] == "local-xgboost-explainer"
    assert data["parsed_intent"]["pickup_zone_code"] == "BLR-KOR"
    assert data["parsed_intent"]["dropoff_zone_code"] == "BLR-WFD"
    assert data["suggested_quote"] is not None
    assert "₹" in data["answer"]


@pytest.mark.asyncio
async def test_event_stream_pipeline_fallback_processes_events():
    pipeline = EventStreamPipeline()
    received: list[tuple[str, dict]] = []

    async def _on_event(topic: str, env: dict) -> None:
        received.append((topic, env))

    pipeline.register_handler(_on_event)
    await pipeline.start()
    try:
        await pipeline.publish("uber.ride.requested", {"zone_code": "BLR-KOR", "ride_id": 99})
        await asyncio.sleep(0.1)
        status = pipeline.status()
        assert status["mode"] == "in_memory_fallback"
        assert status["events_processed"] >= 1
        assert len(received) == 1
        assert received[0][0] == "uber.ride.requested"
    finally:
        await pipeline.stop()
