"""
Regression tests for TailorBird v4.1.0 bulk garment deletion & data isolation.
"""

import os
import sys
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import HTTPException
from app.services.wardrobe_service import WardrobeService


def test_bulk_delete_owned_and_unauthorized_partial_failure():
    user_id = uuid.uuid4()
    other_user_id = uuid.uuid4()
    owned_1 = uuid.uuid4()
    owned_2 = uuid.uuid4()
    foreign_id = uuid.uuid4()

    db = MagicMock()
    svc = WardrobeService(db)

    fake_items = {
        owned_1: SimpleNamespace(id=owned_1, user_id=user_id, media_asset_id=None),
        owned_2: SimpleNamespace(id=owned_2, user_id=user_id, media_asset_id=None),
    }

    def fake_get_item(item_id, uid):
        if item_id in fake_items and uid == user_id:
            return fake_items[item_id]
        raise HTTPException(status_code=404, detail="Not found")

    svc.get_item = MagicMock(side_effect=fake_get_item)
    svc.repo = MagicMock()

    with patch("app.services.wardrobe_service.SuggestionCacheRepository") as mock_cache:
        res = svc.bulk_delete_items([owned_1, owned_1, owned_2, foreign_id], user_id)

    assert res["deleted_count"] == 2
    assert res["failed_count"] == 1
    assert set(res["deleted_ids"]) == {str(owned_1), str(owned_2)}
    assert res["failed_ids"] == [str(foreign_id)]
    assert svc.repo.delete.call_count == 2
    mock_cache.return_value.invalidate_user_caches.assert_called_once_with(user_id)
