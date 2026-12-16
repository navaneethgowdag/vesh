import uuid
import pytest
from fastapi.testclient import TestClient
from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_weather_endpoint_and_coordinates(client):
    """Verify Open-Meteo weather endpoint with city and direct coordinates."""
    # 1. Default / City request
    res = client.get("/api/v1/weather/current?city=Paris")
    assert res.status_code == 200, res.text
    data = res.json()
    assert "city" in data
    assert "temp" in data
    assert "feels_like" in data
    assert "humidity" in data
    assert "condition" in data
    assert "rain_probability" in data
    assert "wind_speed" in data
    assert isinstance(data["temp"], (int, float))

    # 2. Coordinates request (e.g. Tokyo coordinates)
    coord_res = client.get("/api/v1/weather/current?latitude=35.6762&longitude=139.6503")
    assert coord_res.status_code == 200, coord_res.text
    coord_data = coord_res.json()
    assert coord_data["latitude"] == pytest.approx(35.6762, 0.01)
    assert coord_data["longitude"] == pytest.approx(139.6503, 0.01)
    assert isinstance(coord_data["temp"], (int, float))


def test_profile_update_lifecycle(client):
    """Verify authenticated user profile update against actual Neon schema."""
    suffix = uuid.uuid4().hex[:8]
    username = f"user_{suffix}"
    email = f"user_{suffix}@stylesphere.dev"
    password = "SecurePassword123!"

    # 1. Register
    reg_res = client.post(
        "/api/v1/auth/register",
        json={"username": username, "email": email, "password": password, "display_name": "Original Name"},
    )
    assert reg_res.status_code == 201
    token = reg_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Unauthenticated PATCH is rejected
    client.cookies.clear()
    unauth_patch = client.patch("/api/v1/users/me", json={"display_name": "Hacker Name"})
    assert unauth_patch.status_code == 401

    # 3. Authenticated PATCH updates display_name
    patch_res = client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={
            "display_name": "Updated Stylist",
            "profile_image_url": "https://images.unsplash.com/photo-1534528741775-53994a69daeb",
        },
    )
    assert patch_res.status_code == 200, patch_res.text
    updated_data = patch_res.json()
    assert updated_data["display_name"] == "Updated Stylist"
    assert "https://images.unsplash.com/photo-1534528741775-53994a69daeb" in updated_data["profile_image_url"]

    # 4. Verify /auth/me reflects the updated profile
    me_res = client.get("/api/v1/auth/me", headers=headers)
    assert me_res.status_code == 200
    assert me_res.json()["display_name"] == "Updated Stylist"
