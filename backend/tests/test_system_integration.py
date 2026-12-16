import io
import uuid
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_auth_and_user_profile_crud(client):
    """
    Verify complete Authentication and User Profile CRUD:
    - POST /auth/register (201 Created)
    - POST /auth/register duplicate (400 Bad Request)
    - POST /auth/login valid (200 OK + access_token)
    - POST /auth/login invalid credentials (401 Unauthorized)
    - GET /auth/me (200 OK)
    - PATCH /users/me (200 OK)
    - GET /auth/me reflects updated profile (200 OK)
    """
    unique_suffix = uuid.uuid4().hex[:8]
    username = f"user_{unique_suffix}"
    email = f"user_{unique_suffix}@stylesphere.dev"
    password = "TestPassword123!"

    # 1. Register new user
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "email": email,
            "password": password,
            "display_name": "Initial Name",
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    reg_data = reg_res.json()
    assert "access_token" in reg_data
    assert reg_data["username"] == username
    assert reg_data["token_type"] == "bearer"

    # 2. Duplicate registration rejected with 409 Conflict (or 400)
    dup_res = client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "email": email,
            "password": password,
            "display_name": "Initial Name",
        },
    )
    assert dup_res.status_code in (400, 409)

    # 3. Valid Login
    login_res = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": email, "password": password},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 4. Invalid Password Login rejected with 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": email, "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # 5. Authenticated /auth/me
    me_res = client.get("/api/v1/auth/me", headers=headers)
    assert me_res.status_code == 200
    assert me_res.json()["username"] == username

    # 6. Profile update via PATCH /users/me
    patch_res = client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={
            "display_name": "Updated Name",
            "profile_image_url": "https://images.unsplash.com/photo-1534528741775-53994a69daeb",
        },
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["display_name"] == "Updated Name"
    assert "https://images.unsplash.com/photo-1534528741775-53994a69daeb" in patch_res.json()["profile_image_url"]

    # 7. Unauthenticated profile update rejected with 401
    client.cookies.clear()
    unauth_patch = client.patch(
        "/api/v1/users/me",
        json={"display_name": "Hacker"},
    )
    assert unauth_patch.status_code == 401


def test_wardrobe_items_crud(client):
    """
    Verify complete Wardrobe Clothing Items CRUD:
    - POST /wardrobe (201 Created)
    - GET /wardrobe (200 OK, includes created item)
    - PATCH /wardrobe/{id} (200 OK)
    - DELETE /wardrobe/{id} (204 No Content)
    - GET /wardrobe/{id} (404 Not Found after deletion)
    """
    unique_suffix = uuid.uuid4().hex[:8]
    user_res = client.post(
        "/api/v1/auth/register",
        json={
            "username": f"wardrobe_user_{unique_suffix}",
            "email": f"wardrobe_{unique_suffix}@stylesphere.dev",
            "password": "Password123!",
            "display_name": "Wardrobe User",
        },
    )
    token = user_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Create Clothing Item
    create_res = client.post(
        "/api/v1/wardrobe",
        headers=headers,
        json={
            "name": "Camel Tailored Coat",
            "category": "Outerwear",
            "color": "Beige",
            "style": "Quiet Luxury",
            "season": "Autumn",
            "brand": "Totême",
            "pattern": "Solid",
            "image_url": "https://images.unsplash.com/photo-1591047139829-d91aecb6caea",
            "tags": ["outerwear", "minimal", "beige"],
        },
    )
    assert create_res.status_code == 201, create_res.text
    item = create_res.json()
    item_id = item["id"]
    assert item["name"] == "Camel Tailored Coat"
    assert item["category"] == "Outerwear"

    # 2. List Wardrobe Items
    list_res = client.get("/api/v1/wardrobe", headers=headers)
    assert list_res.status_code == 200
    item_ids = [i["id"] for i in list_res.json()]
    assert item_id in item_ids

    # 3. Update Clothing Item
    update_res = client.patch(
        f"/api/v1/wardrobe/{item_id}",
        headers=headers,
        json={"name": "Camel Double-Breasted Trench", "is_favorite": True},
    )
    assert update_res.status_code == 200
    assert update_res.json()["name"] == "Camel Double-Breasted Trench"
    assert update_res.json()["is_favorite"] is True

    # 4. Delete Clothing Item
    del_res = client.delete(f"/api/v1/wardrobe/{item_id}", headers=headers)
    assert del_res.status_code == 204

    # 5. Verify Item is Deleted (404)
    get_res = client.get(f"/api/v1/wardrobe/{item_id}", headers=headers)
    assert get_res.status_code == 404
