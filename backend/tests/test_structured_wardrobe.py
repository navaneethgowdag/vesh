"""Structure, model dispatch, and persisted wardrobe contracts. No image generation."""

from datetime import date, timedelta, time
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core.database import SessionLocal
from app.main import app
from app.models.calendar_event import CalendarEvent
from app.models.clothing import Clothing
from app.models.user import User
from app.models.wear_history import WearHistory
from app.schemas.recommendation import RecommendationResponse
from app.services import garment_rules as rules
from app.services.extratrees_ranker_service import extratrees_ranker_service as ranker
from app.services.weekly_planner_service import WeeklyPlannerService


def piece(name, **info):
    analysis = SimpleNamespace(
        feature_vector={"verified_attributes": {"category_specific": info}}
    )
    return SimpleNamespace(
        name=name,
        id=uuid4(),
        article_type=name,
        subcategory=None,
        category=name,
        color="Blue",
        season="Summer",
        pattern="Solid",
        analysis=analysis,
    )


@pytest.mark.parametrize(
    "articles",
    [
        "Shirt,Trousers,Shoes",
        "T-shirt,Jeans,Sneakers",
        "Formal shirt,Chinos,Oxfords",
        "Dress,Heels",
        "Jumpsuit,Flats",
        "Three-piece suit,Dress shoes",
        "Two-piece suit,Loafers",
        "Pantsuit,Heels",
        "Saree,Saree blouse,Heels",
        "Kurta,Dhoti,Mojari",
        "Traditional shirt,Dhoti,Jutti",
        "Sherwani,Churidar,Mojari",
        "Kurta-pajama set,Mojari",
        "Lehenga skirt,Choli,Dupatta,Heels",
        "Lehenga set,Heels",
        "Tracksuit,Sneakers",
        "Co-ord set,Sandals",
        "Anarkali,Leggings,Flats",
        "Kurti,Palazzo pants,Flats",
        "Sharara set,Heels",
        "Salwar kameez set,Heels",
        "Gown,Heels",
    ],
)
def test_complete(articles):
    items = [piece(name) for name in articles.split(",")]
    assert rules.complete(items)
    assert not rules.complete(items[:-1])
    assert not rules.complete(items + [items[-1]])


@pytest.mark.parametrize(
    "articles,missing",
    [
        ("Suit jacket,Shoes", "top or one-piece"),
        ("Shirt,Trousers", "footwear"),
        ("Saree,Heels", "indian_blouse"),
        ("Lehenga skirt,Choli,Heels", "indian_dupatta"),
        ("Kurta,Jutti", "indian_bottom"),
        ("Sherwani,Jeans,Mojari", "indian_bottom"),
    ],
)
def test_gap(articles, missing):
    combos, gaps = rules.assemble([piece(n) for n in articles.split(",")])
    assert not combos and missing in gaps


def test_included_components():
    sari = piece("Saree", included_components=["indian_blouse"])
    assert rules.complete([sari, piece("Heels")])
    assert not rules.complete([sari, piece("Saree blouse"), piece("Heels")])
    assert not rules.complete(
        [piece("Kurta-pajama set"), piece("Jeans"), piece("Shoes")]
    )


def test_weather():
    base = [piece("Dress"), piece("Shoes")]
    coat, rain = piece("Coat", weight="heavy"), piece("Raincoat", water_resistant=True)
    assert rules.with_layer(base, [coat], {}) == base
    assert coat in rules.with_layer(base, [coat], {"needs_warm_outerwear": True})
    assert rain in rules.with_layer(
        base,
        [coat, rain],
        {"rainwear_action": "recommended", "avoid_heavy_layers": True},
    )
    pool = [piece("Umbrella"), piece("Sunglasses")]
    assert not rules.extras(pool, "Travel", {}, base)
    assert (
        rules.extras(pool, "Travel", {"umbrella_action": "recommended"}, base)
        == pool[:1]
    )
    assert rules.activity_window(
        SimpleNamespace(start_time=time(9), end_time=time(14))
    ) == (9, 14)


def test_mixed_batch(monkeypatch):
    class Predictor:
        def predict(self, frame):
            assert len(frame) == 1 and frame.iloc[0]["occasion"] == "Formal"
            return [0.83]

    monkeypatch.setattr(ranker, "is_loaded", True)
    monkeypatch.setattr(ranker, "model", Predictor())
    assert ranker.predict_candidate_scores(
        [
            [piece("Shirt"), piece("Trousers"), piece("Shoes")],
            [piece("Dress"), piece("Heels")],
        ],
        occasion="Interview",
    ) == [0.83, None]


@pytest.fixture
def closet():
    with SessionLocal() as db:
        user = User(
            id=uuid4(),
            username=uuid4().hex[:12],
            email=f"{uuid4().hex}@example.com",
            password_hash="mock",
        )
        db.add(user)
        db.commit()

        def add(name, luxury=False):
            item = Clothing(
                id=uuid4(),
                user_id=user.id,
                name=name,
                category=name,
                article_type=name,
                color="White",
            )
            item.is_finalized = True
            item.processing_status = "completed"
            item.is_vault_item = luxury
            db.add(item)
            db.commit()
            return item

        app.dependency_overrides[get_current_user] = lambda: user
        try:
            with TestClient(app) as client:
                yield client, user, db, add
        finally:
            app.dependency_overrides.pop(get_current_user, None)


def generate(client, luxury=False):
    res = client.post(
        "/api/v1/recommendations/generate",
        json={
            "occasion": "Wedding" if luxury else "Office",
            "recommendation_mode": "occasion",
            "wardrobe_group": "luxury_vault" if luxury else "daily_rotation",
            "force_regenerate": True,
            "weather_preference": "ignore",
            "limit": 1,
        },
    )
    assert res.status_code == 200, res.text
    return RecommendationResponse.model_validate(res.json()[0])


def test_vault_and_daily(closet):
    client, user, db, add = closet
    daily = [add(n) for n in ["Shirt", "Trousers", "Shoes", "Watch"]]
    gown = add("Gown", True)
    assert generate(client, True).outfit is None
    prep = client.post("/api/v1/vault/event-prep", json={"occasion": "Wedding"})
    assert prep.status_code == 200
    assert prep.json()["missing_components"][0]["slot"] == "footwear"
    assert [i["id"] for i in prep.json()["eligible_vault_items"]] == [str(gown.id)]
    shoes = add("Heels", True)
    necklace = add("Necklace", True)
    assert {i.id for i in generate(client, True).outfit.clothing_items} == {
        gown.id,
        shoes.id,
        necklace.id,
    }
    rec = generate(client)
    assert {i.id for i in rec.outfit.clothing_items} == {i.id for i in daily}
    assert (
        client.get("/api/v1/recommendations/occasion-availability").status_code == 200
    )
    saved = client.post(
        "/api/v1/recommendations/feedback",
        json={"recommendation_id": str(rec.id), "action": "save"},
    )
    assert saved.status_code == 200 and saved.json()["action"] == "save"


def test_corrections_and_isolation(closet):
    client, user, db, add = closet
    item = add("Dress")
    path = f"/api/v1/clothing/{item.id}/attributes"
    response = client.patch(
        path,
        json={
            "article_type": "Saree",
            "suitable_occasions": ["wedding", "festival"],
            "category_specific": {"included_components": ["indian_blouse"]},
            "is_vault_item": True,
        },
    )
    assert response.status_code == 200, response.text
    db.refresh(item)
    assert item.is_vault_item and set(item.suitable_occasions) == {
        "wedding",
        "festival",
    }
    assert rules.suitable(item, "Wedding") and not rules.suitable(item, "Sports")
    assert rules.complete([item, piece("Heels")])
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=uuid4())
    assert client.patch(path, json={"article_type": "Dress"}).status_code in (403, 404)


@pytest.mark.asyncio
async def test_planner_event_and_wear(closet):
    client, user, db, add = closet
    start = date.today() + timedelta(days=7 - date.today().weekday())
    for name in ["Shirt", "Polo shirt", "Trousers", "Shoes", "Sneakers", "Jeans"]:
        add(name)
    vault = {add(n, True).id for n in ["Lehenga set", "Heels"]}
    db.add(
        CalendarEvent(
            user_id=user.id,
            event_date=start,
            title="Wedding",
            occasion="Wedding",
            event_type="special_event",
        )
    )
    db.commit()
    planner = WeeklyPlannerService(db)
    plan = await planner.generate_weekly_plan(user.id, week_start_date=start)
    days = sorted(plan.days, key=lambda d: d.plan_date)
    assert len(days) == 7
    assert {i.id for i in days[0].outfit.clothing_items} == vault
    tops = [
        {i.id for i in d.outfit.clothing_items if rules.role(i) == "western_top"}
        for d in days[1:3]
    ]
    assert all(tops) and tops[0].isdisjoint(tops[1])
    for _ in range(2):
        planner.update_day_status(user.id, plan.id, days[0].id, "worn")
    wears = db.query(WearHistory).filter_by(user_id=user.id).all()
    assert len(wears) == 1 and wears[0].worn_at.date() == start
    assert (
        db.query(CalendarEvent)
        .filter_by(
            user_id=user.id,
            event_date=start,
            outfit_id=days[0].outfit_id,
            status="completed",
        )
        .count()
        == 1
    )


def test_batch_corrections(closet):
    client, user, db, add = closet
    items = [add("Top"), add("Dress")]
    result = client.post(
        "/api/v1/model-learning/clothing/batch-review",
        json={
            "reviews": [
                {
                    "clothing_id": str(i.id),
                    "attribute_decisions": {"article_type": name},
                    "vault_updates": {"is_vault_item": luxury, "user_id": str(uuid4())},
                }
                for i, name, luxury in zip(items, ["Shirt", "Gown"], [False, True])
            ]
        },
    )
    assert result.status_code == 200, result.text
    db.expire_all()
    assert [i.article_type for i in items] == ["Shirt", "Gown"]
    assert [i.is_vault_item for i in items] == [False, True]
    assert all(i.user_id == user.id for i in items)


def test_available_legacy_and_unavailable(closet):
    client, user, db, add = closet
    dress, shoes = add("Dress"), add("Heels")
    dress.analysis.feature_vector = {
        "verified_attributes": {"is_finalized": True},
        "vault": {"wardrobe_groups": ["luxury_special"]},
    }
    db.commit()
    assert not dress.is_vault_item
    assert generate(client).outfit
    shoes.laundry_status = "unavailable"
    db.commit()
    assert generate(client).outfit is None


def test_weather_and_activity_window():
    assert rules.activity_window(None, "19:00") == (19, 22)
    assert rules.activity_window(None, "Morning") == (6, 11)
    assert rules.activity_window(None, "invalid") == (6, 22)
    assert rules.suitable(piece("Sports shoes"), "Gym")
    assert not rules.suitable(piece("Gym shorts"), "Office")


def test_photo_review_and_batch_queue(closet, monkeypatch):
    """Use repository fixtures and a private local S3 emulator only."""
    from pathlib import Path
    from app.core.config import settings
    from app.services.job_service import JobService

    if (
        settings.B2_ENDPOINT_URL != "http://127.0.0.1:5005"
        or settings.B2_BUCKET_NAME != "vesh-local"
    ):
        pytest.skip("Requires the local vesh S3 emulator")
    client, user, db, add = closet
    photos = Path(__file__).parents[1] / "static" / "uploads"
    files = [
        (name, (photos / name).read_bytes(), "image/webp")
        for name in ["1e94ef41bfca_feed.webp", "8f67efb8fab0_feed.webp"]
    ]
    response = client.post("/api/v1/clothing/upload", files={"file": files[0]})
    assert response.status_code == 202, response.text
    cid = response.json()["item_id"]
    path = f"/api/v1/clothing/{cid}"
    assert client.get(path + "/attributes").json()["current_attributes"]["article_type"]
    result = client.post(
        path + "/finalize",
        json={
            "verified_attributes": {
                "article_type": "Suit jacket",
                "base_colour": "Black",
                "is_vault_item": True,
                "suitable_occasions": ["office", "interview"],
                "seasons": ["Winter"],
                "category_specific": {"weight": "heavy", "water_resistant": False},
            }
        },
    )
    assert result.status_code == 200, result.text
    attrs = client.get(path + "/attributes").json()["current_attributes"]
    assert attrs["article_type"] == "Suit jacket" and attrs["is_vault_item"]
    assert attrs["category_specific"]["water_resistant"] is False
    queued = []
    monkeypatch.setattr(
        JobService,
        "enqueue_garment_processing_batch",
        lambda self, jobs: queued.extend(jobs),
    )
    result = client.post(
        "/api/v1/clothing/batch-upload",
        files=[("files", f) for f in files],
        data={"wardrobe_group": "luxury_special"},
    )
    assert result.status_code == 202, result.text
    assert len(queued) == 2
    for job in queued:
        item = db.get(Clothing, job["clothing_id"])
        assert item.is_vault_item and item.user_id == user.id and not item.is_finalized
