import os
import io
import time
import uuid
from datetime import datetime, timezone, timedelta
import pytest
from PIL import Image
from fastapi.testclient import TestClient

from app.main import app
from app.ai.fashion_model import fashion_model_service
from app.services.cache_service import cache_service


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def register_user(client: TestClient, prefix: str = "moment_user"):
    suffix = uuid.uuid4().hex[:8]
    username = f"{prefix}_{suffix}"
    email = f"{username}@test.com"
    password = "Password123!"

    res = client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "email": email,
            "password": password,
            "display_name": f"Tester {suffix}",
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    return {
        "id": data["user_id"],
        "username": username,
        "token": data["access_token"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }


def create_sample_image_bytes() -> bytes:
    """Generate a small valid JPEG in-memory."""
    buf = io.BytesIO()
    img = Image.new("RGB", (300, 400), color=(180, 120, 200))
    img.save(buf, format="JPEG")
    return buf.getvalue()


def create_sample_video_bytes() -> bytes:
    """Generate a minimal valid MP4 header bytes."""
    # Standard MP4 ftyp box header (32 bytes)
    ftyp = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2mp41\x00\x00\x00\x08free"
    return ftyp + b"\x00" * 64


# ============================================================================
# PART 1: RENDER DEPLOYMENT & HEALTH CHECKS
# ============================================================================

def test_liveness_health_endpoint(client: TestClient):
    """
    Render health check path (/health) must return 200 immediately
    with zero blocking I/O.
    """
    t0 = time.time()
    res = client.get("/health")
    elapsed = time.time() - t0

    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["app"] == "TailorBird"
    assert elapsed < 1.0, f"Health check took too long: {elapsed:.3f}s"


def test_readiness_probe_dependencies(client: TestClient):
    """
    /ready probe inspects database, redis, background jobs, and ai_model.
    """
    res = client.get("/ready")
    assert res.status_code in (200, 503)
    data = res.json()
    assert "status" in data
    assert "database" in data
    assert "ai_model" in data
    assert "redis" in data
    assert "background_jobs" in data


def test_fashion_model_cpu_enforcement():
    """
    Verifies that on Render (or with FORCE_CPU='true'),
    model device strictly evaluates to torch.device('cpu') to prevent CUDA hangs.
    """
    assert fashion_model_service.device.type == "cpu"


# ============================================================================
# PART 2: 24-HOUR MOMENTS DIRECT UPLOAD & MEDIA HANDLING
# ============================================================================
