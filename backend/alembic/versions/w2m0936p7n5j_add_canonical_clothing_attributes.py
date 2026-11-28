"""Add canonical clothing attribute columns, confidence, provenance, and versions

Revision ID: w2m0936p7n5j
Revises: v1l9825o6m4i
Create Date: 2026-11-27 11:12:00.000000

"""
from typing import Sequence, Union
import json
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "w2m0936p7n5j"
down_revision: Union[str, None] = "v1l9825o6m4i"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _json_type():
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = {c["name"] for c in insp.get_columns("clothing")}

    new_cols = [
        ("article_type", sa.Column("article_type", sa.String(length=80), nullable=True)),
        ("master_category", sa.Column("master_category", sa.String(length=50), nullable=True)),
        ("seasons", sa.Column("seasons", _json_type(), nullable=True)),
        ("usages", sa.Column("usages", _json_type(), nullable=True)),
        ("attribute_confidence", sa.Column("attribute_confidence", _json_type(), nullable=True)),
        ("attribute_provenance", sa.Column("attribute_provenance", _json_type(), nullable=True)),
        ("classification_status", sa.Column("classification_status", sa.String(length=40), nullable=True)),
        ("attribute_confirmation_status", sa.Column("attribute_confirmation_status", sa.String(length=40), nullable=True)),
        ("classifier_version", sa.Column("classifier_version", sa.String(length=50), nullable=True)),
        ("feature_schema_version", sa.Column("feature_schema_version", sa.String(length=50), nullable=True)),
    ]

    for col_name, col_def in new_cols:
        if col_name not in existing:
            op.add_column("clothing", col_def)

    # Safe, non-destructive backfill for existing wardrobe records
    from app.core.clothing_taxonomy import (
        FEATURE_SCHEMA_VERSION,
        normalize_master_category,
        normalize_seasons,
        normalize_usages,
    )

    rows = bind.execute(
        sa.text("SELECT id, category, subcategory, season, occasion, color FROM clothing")
    ).fetchall()

    for row in rows:
        item_id, category, subcategory, season_raw, occasion_raw, color_raw = row
        norm_master = normalize_master_category(None, subcategory or category, subcategory or category)
        norm_seasons = normalize_seasons(season_raw, allow_all_seasons=True)
        norm_usages = normalize_usages(occasion_raw)

        # Keep unknown values NULL rather than fabricating defaults
        seasons_param = json.dumps(norm_seasons) if norm_seasons else None
        usages_param = json.dumps(norm_usages) if norm_usages else None
        cls_status = "completed" if (category and color_raw) else "pending"

        seasons_expr = "CAST(:seasons AS JSONB)" if bind.dialect.name == "postgresql" else ":seasons"
        usages_expr = "CAST(:usages AS JSONB)" if bind.dialect.name == "postgresql" else ":usages"

        bind.execute(
            sa.text(
                "UPDATE clothing SET "
                "master_category = COALESCE(master_category, :mc), "
                f"seasons = COALESCE(seasons, {seasons_expr}), "
                f"usages = COALESCE(usages, {usages_expr}), "
                "classification_status = COALESCE(classification_status, :cls_status), "
                "feature_schema_version = COALESCE(feature_schema_version, :fsv) "
                "WHERE id = :id"
            ),
            {
                "id": item_id,
                "mc": norm_master,
                "seasons": seasons_param,
                "usages": usages_param,
                "cls_status": cls_status,
                "fsv": FEATURE_SCHEMA_VERSION,
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = {c["name"] for c in insp.get_columns("clothing")}
    for col_name in (
        "feature_schema_version",
        "classifier_version",
        "attribute_confirmation_status",
        "classification_status",
        "attribute_provenance",
        "attribute_confidence",
        "usages",
        "seasons",
        "master_category",
        "article_type",
    ):
        if col_name in existing:
            op.drop_column("clothing", col_name)
