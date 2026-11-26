"""FastAPI application entrypoint, lifespan management, and WebSocket stream endpoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api import auth, copilot, drivers, ops, pricing, rides, zones
from backend.app.api.ops import demand_window_tracker
from backend.app.core.config import get_settings
from backend.app.core.database import Base, SessionLocal, engine
from backend.app.services.kafka_pipeline import event_pipeline
from backend.app.services.pricing_service import pricing_service
from backend.app.services.seed import seed_initial_data
from backend.app.services.ws_manager import ws_manager


async def _handle_stream_event(topic: str, envelope: dict) -> None:
    """Update sliding-window demand metrics and forward stream events to connected clients."""
    zone_code = envelope.get("zone_code")
    if topic == "uber.ride.requested" and isinstance(zone_code, str):
        delta = int(envelope.get("simulated_demand_delta", 1))
        demand_window_tracker.record_demand(zone_code, count=max(1, abs(delta)))
    await ws_manager.broadcast("kafka_event", envelope)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()

    pricing_service.ensure_model_loaded()
    event_pipeline.register_handler(_handle_stream_event)
    await event_pipeline.start()
    try:
        yield
    finally:
        await event_pipeline.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(auth.router)
    application.include_router(zones.router)
    application.include_router(pricing.router)
    application.include_router(rides.router)
    application.include_router(drivers.router)
    application.include_router(ops.router)
    application.include_router(copilot.router)

    @application.get("/health", tags=["health"])
    def health():
        return {
            "status": "ok",
            "kafka_mode": event_pipeline.status()["mode"],
            "model_loaded": bool(pricing_service.get_metadata()),
        }

    @application.websocket("/ws/live")
    async def websocket_live(websocket: WebSocket):
        await ws_manager.connect(websocket)
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            await ws_manager.disconnect(websocket)

    return application


app = create_app()
