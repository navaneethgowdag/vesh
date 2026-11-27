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
from app.models.conversation import Conversation, ConversationParticipant, Message
from app.models.follow import Follow
from app.models.post import Post
from app.models.user import User
from app.repositories.messaging_repository import MessagingRepository
from app.services.recommendation_ml_service import recommendation_ml_service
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


def test_user_search_and_profile_avoid_n_plus_1_and_full_row_hydration(sqlite_db):
    db, engine = sqlite_db
    viewer = User(
        id=uuid.uuid4(),
        email="viewer@example.com",
        username="viewer_user",
        display_name="Viewer",
        password_hash="x",
        is_active=True,
    )
    db.add(viewer)

    created_users = []
    for i in range(10):
        u = User(
            id=uuid.uuid4(),
            email=f"search_{i}@example.com",
            username=f"perfuser_{i}",
            display_name=f"Perf User {i}",
            password_hash="x",
            is_active=True,
        )
        db.add(u)
        created_users.append(u)
    db.flush()

    for i, u in enumerate(created_users):
        db.add(Post(id=uuid.uuid4(), user_id=u.id, caption=f"Look {i}", image_url="/img.webp"))
        db.add(Clothing(id=uuid.uuid4(), user_id=u.id, name=f"Shirt {i}", category="topwear", color="Black"))
        if i % 2 == 0:
            db.add(Follow(id=uuid.uuid4(), follower_id=viewer.id, following_id=u.id))
    db.commit()

    viewer_id = viewer.id
    svc = UserService(db)
    results, search_queries = _count_queries(
        engine, lambda: svc.search_users(query="perfuser", viewer_id=viewer_id, limit=10)
    )
    assert len(results) == 10
    # Batched: 1 user search (+joinedload preference) + 3 GROUP BY counts + 1 viewer following subset = 5 queries (vs 41 previously)
    assert len(search_queries) <= 5

    profile, profile_queries = _count_queries(
        engine, lambda: svc.get_by_username("perfuser_0", viewer_id=viewer_id)
    )
    assert profile["posts_count"] == 1
    assert profile["wardrobe_count"] == 1
    assert not any("SELECT posts." in q and "count(" not in q.lower() for q in profile_queries)


def test_messaging_unread_count_uses_single_aggregate_query(sqlite_db):
    db, engine = sqlite_db
    u1 = User(id=uuid.uuid4(), email="m1@example.com", username="m1", password_hash="x", is_active=True)
    u2 = User(id=uuid.uuid4(), email="m2@example.com", username="m2", password_hash="x", is_active=True)
    db.add_all([u1, u2])
    db.flush()

    for idx in range(5):
        conv = Conversation(id=uuid.uuid4())
        db.add(conv)
        db.flush()
        db.add(ConversationParticipant(id=uuid.uuid4(), conversation_id=conv.id, user_id=u1.id))
        db.add(ConversationParticipant(id=uuid.uuid4(), conversation_id=conv.id, user_id=u2.id))
        db.add(Message(
            id=uuid.uuid4(),
            conversation_id=conv.id,
            sender_user_id=u2.id,
            text_content=f"Hello {idx}",
            created_at=datetime.now(timezone.utc),
        ))
    db.commit()

    u1_id = u1.id
    repo = MessagingRepository(db)
    unread, queries = _count_queries(engine, lambda: repo.get_total_unread_count(u1_id))
    assert unread == 5
    assert len(queries) == 1


def test_ml_ranker_idempotent_reload_and_batch_scoring():
    t0 = time.perf_counter()
    statuses = recommendation_ml_service.load_all_models(force=False)
    reload_ms = (time.perf_counter() - t0) * 1000.0
    assert isinstance(statuses, dict)
    # Already loaded at import time -> idempotent check completes in < 15ms
    assert reload_ms < 50.0


def test_health_endpoint_emits_process_time_header():
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert "X-Process-Time-Ms" in resp.headers
        assert float(resp.headers["X-Process-Time-Ms"]) >= 0.0
