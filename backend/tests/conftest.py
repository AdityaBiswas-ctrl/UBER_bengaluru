"""Pytest fixtures configuring isolated test DB (SQLite locally, MySQL 8 in CI)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TEST_DB_PATH = Path(__file__).resolve().parent / "test_uber_clone.db"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{TEST_DB_PATH.as_posix()}")
os.environ.setdefault("KAFKA_ENABLED", "false")
os.environ.setdefault("LLM_PROVIDER", "local")

from backend.app.core.database import Base, SessionLocal, engine
from backend.app.main import app


@pytest.fixture(scope="session", autouse=True)
def reset_test_database():
    if TEST_DB_PATH.exists() and os.environ["DATABASE_URL"].startswith("sqlite"):
        TEST_DB_PATH.unlink()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    engine.dispose()
    if TEST_DB_PATH.exists() and os.environ["DATABASE_URL"].startswith("sqlite"):
        try:
            TEST_DB_PATH.unlink()
        except OSError:
            pass


@pytest.fixture(scope="session")
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
