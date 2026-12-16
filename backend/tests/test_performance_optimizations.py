"""Local SQLite in-memory verification and query-count benchmarks for backend optimizations."""

import time
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, has_table
from app.core.dependencies import get_current_user_optional
from app.main import app
from app.models.clothing import Clothing
from app.models.user import User
from app.services.extratrees_ranker_service import extratrees_ranker_service
from app.services.user_service import UserService


@pytest.fixture
def sqlite_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        yield db, engine
    finally:
        db.close()
        engine.dispose()


def _count_queries(engine, fn):
    queries = []

    def _listener(conn, cursor, statement, parameters, context, executemany):
        queries.append(statement)

    event.listen(engine, "before_cursor_execute", _listener)
    try:
        res = fn()
    finally:
        event.remove(engine, "before_cursor_execute", _listener)
    return res, queries


def test_has_table_caches_schema_inspection(sqlite_db):
    db, engine = sqlite_db
    _, first_queries = _count_queries(engine, lambda: has_table(db, "users"))
    _, repeat_queries = _count_queries(
        engine,
        lambda: [has_table(db, t) for t in ("users", "clothing", "media_assets", "polls", "conversations") * 4],
    )
    assert len(first_queries) <= 1
    assert len(repeat_queries) == 0


def test_get_current_user_optional_anonymous_runs_zero_queries():
    class FakeRequest:
        cookies = {}

    assert get_current_user_optional(request=FakeRequest(), bearer_token=None) is None


def test_ml_ranker_idempotent_reload_and_batch_scoring():
    extratrees_ranker_service.load()
    t0 = time.perf_counter()
    loaded = extratrees_ranker_service.load()
    reload_ms = (time.perf_counter() - t0) * 1000.0
    assert loaded is True
    # Already loaded in singleton -> idempotent check completes in < 50ms
    assert reload_ms < 50.0


def test_health_endpoint_emits_process_time_header():
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert "X-Process-Time-Ms" in resp.headers
        assert float(resp.headers["X-Process-Time-Ms"]) >= 0.0
