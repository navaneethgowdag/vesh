"""Read only the current owner's Vault with an eager fallback during migration."""

from sqlalchemy import column, table
from sqlalchemy.orm import joinedload

from app.core.database import has_table
from app.models.clothing import Clothing

membership = table("occasion_vault_items", column("clothing_id"), column("user_id"))


def list_owned_vault(db, user_id):
    query = db.query(Clothing).options(
        joinedload(Clothing.analysis), joinedload(Clothing.media_asset)
    ).filter(Clothing.user_id == user_id)
    if has_table(db, membership.name):
        query = query.join(membership, membership.c.clothing_id == Clothing.id).filter(
            membership.c.user_id == user_id
        )
    items = query.order_by(Clothing.created_at.desc(), Clothing.id).all()
    return [item for item in items if item.is_vault_item]
