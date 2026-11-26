"""Apache Kafka event streaming pipeline with graceful in-memory async fallback."""

from __future__ import annotations

import asyncio
import json
from collections import deque
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer

from backend.app.core.config import get_settings

TOPICS = (
    "uber.ride.requested",
    "uber.driver.telemetry",
    "uber.ride.completed",
)


class EventStreamPipeline:
    """Publishes and consumes domain events via Kafka or in-process async queue fallback."""

    def __init__(self) -> None:
        self._producer: AIOKafkaProducer | None = None
        self._consumer: AIOKafkaConsumer | None = None
        self._consumer_task: asyncio.Task | None = None
        self._fallback_queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue()
        self._mode: str = "in_memory_fallback"
        self._processed_count: int = 0
        self._recent_events: deque[dict[str, Any]] = deque(maxlen=40)
        self._handlers: list[Callable[[str, dict[str, Any]], Awaitable[None]]] = []
        self._running: bool = False

    def register_handler(
        self, handler: Callable[[str, dict[str, Any]], Awaitable[None]]
    ) -> None:
        self._handlers.append(handler)

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        settings = get_settings()

        if settings.kafka_enabled:
            try:
                producer = AIOKafkaProducer(
                    bootstrap_servers=settings.kafka_bootstrap_servers,
                    request_timeout_ms=2500,
                    value_serializer=lambda v: json.dumps(v).encode("utf-8"),
                )
                await asyncio.wait_for(producer.start(), timeout=3.0)
                consumer = AIOKafkaConsumer(
                    *TOPICS,
                    bootstrap_servers=settings.kafka_bootstrap_servers,
                    group_id="uber-bengaluru-pricing-workers",
                    auto_offset_reset="latest",
                    value_deserializer=lambda v: json.loads(v.decode("utf-8")),
                )
                await asyncio.wait_for(consumer.start(), timeout=3.0)
                self._producer = producer
                self._consumer = consumer
                self._mode = "kafka"
                self._consumer_task = asyncio.create_task(self._consume_kafka())
                return
            except Exception:
                if self._producer:
                    await self._producer.stop()
                if self._consumer:
                    await self._consumer.stop()
                self._producer = None
                self._consumer = None

        self._mode = "in_memory_fallback"
        self._consumer_task = asyncio.create_task(self._consume_fallback())

    async def stop(self) -> None:
        self._running = False
        if self._consumer_task:
            self._consumer_task.cancel()
            try:
                await self._consumer_task
            except asyncio.CancelledError:
                pass
            self._consumer_task = None
        if self._consumer:
            await self._consumer.stop()
            self._consumer = None
        if self._producer:
            await self._producer.stop()
            self._producer = None

    async def publish(self, topic: str, payload: dict[str, Any]) -> dict[str, Any]:
        envelope = {
            "topic": topic,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            **payload,
        }
        if self._mode == "kafka" and self._producer is not None:
            try:
                await self._producer.send_and_wait(topic, envelope)
                return envelope
            except Exception:
                pass
        await self._fallback_queue.put((topic, envelope))
        return envelope

    async def _dispatch_event(self, topic: str, envelope: dict[str, Any]) -> None:
        self._processed_count += 1
        self._recent_events.appendleft(envelope)
        for handler in self._handlers:
            try:
                await handler(topic, envelope)
            except Exception:
                continue

    async def _consume_kafka(self) -> None:
        assert self._consumer is not None
        try:
            async for msg in self._consumer:
                if not self._running:
                    break
                await self._dispatch_event(msg.topic, msg.value)
        except asyncio.CancelledError:
            raise

    async def _consume_fallback(self) -> None:
        try:
            while self._running:
                topic, envelope = await self._fallback_queue.get()
                await self._dispatch_event(topic, envelope)
                self._fallback_queue.task_done()
        except asyncio.CancelledError:
            raise

    def status(self) -> dict[str, Any]:
        return {
            "mode": self._mode,
            "topics": list(TOPICS),
            "events_processed": self._processed_count,
            "recent_events": list(self._recent_events)[:15],
        }


event_pipeline = EventStreamPipeline()
