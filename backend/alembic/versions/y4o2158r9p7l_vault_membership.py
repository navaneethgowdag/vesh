"""Index explicit Occasion Vault membership without copying garment metadata."""
from alembic import op

revision = "y4o2158r9p7l"
down_revision = "x3n1047q8o6k"
branch_labels = None
depends_on = None


def upgrade():
    # PostgreSQL transactional DDL. Install the trigger before backfilling so
    # concurrent edits cannot be lost between the snapshot and activation.
    op.execute("""
        CREATE TABLE occasion_vault_items (
            clothing_id uuid PRIMARY KEY REFERENCES clothing(id) ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_vault_owner_item ON occasion_vault_items(user_id, clothing_id)")
    op.execute("""
        CREATE FUNCTION tb_in_vault(f jsonb) RETURNS boolean
        LANGUAGE sql IMMUTABLE AS $$
            SELECT CASE WHEN f->'vault' ? 'is_vault_item'
                THEN f#>>'{vault,is_vault_item}' = 'true'
                ELSE f#>>'{vault,is_luxury}' = 'true'
                  OR (f#>>'{vault,wear_tier}' = 'luxury_special'
                      AND f#>>'{provenance,wear_tier}' = 'user_confirmed')
                  OR (f#>>'{provenance,wardrobe_groups}' = 'user_confirmed'
                      AND EXISTS (SELECT FROM jsonb_array_elements_text(
                          CASE WHEN jsonb_typeof(f#>'{vault,wardrobe_groups}') = 'array'
                               THEN f#>'{vault,wardrobe_groups}' ELSE '[]'::jsonb END
                      ) AS g(value) WHERE lower(g.value) = 'luxury_special'))
                END
        $$
    """)
    op.execute("""
        CREATE FUNCTION tb_sync_vault() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE cid uuid;
        BEGIN
            IF TG_OP = 'DELETE' THEN
                cid := OLD.clothing_id;
            ELSE
                cid := NEW.clothing_id;
                IF TG_OP = 'UPDATE' AND OLD.clothing_id <> cid THEN
                    DELETE FROM occasion_vault_items WHERE clothing_id = OLD.clothing_id;
                END IF;
            END IF;
            IF EXISTS (SELECT FROM clothing_analysis a
                       WHERE a.clothing_id = cid AND tb_in_vault(a.feature_vector)) THEN
                INSERT INTO occasion_vault_items (clothing_id, user_id)
                SELECT id, user_id FROM clothing WHERE id = cid
                ON CONFLICT (clothing_id) DO NOTHING;
            ELSE
                DELETE FROM occasion_vault_items WHERE clothing_id = cid;
            END IF;
            RETURN NULL;
        END $$;
    """)
    op.execute("""
        CREATE TRIGGER tb_vault_membership
        AFTER INSERT OR UPDATE OF feature_vector, clothing_id OR DELETE ON clothing_analysis
        FOR EACH ROW EXECUTE FUNCTION tb_sync_vault()
    """)
    op.execute("""
        INSERT INTO occasion_vault_items (clothing_id, user_id)
        SELECT c.id, c.user_id FROM clothing c JOIN clothing_analysis a ON a.clothing_id = c.id
        WHERE tb_in_vault(a.feature_vector)
        ON CONFLICT DO NOTHING
    """)


def downgrade():
    op.execute("DROP TRIGGER tb_vault_membership ON clothing_analysis")
    op.execute("DROP FUNCTION tb_sync_vault()")
    op.execute("DROP FUNCTION tb_in_vault(jsonb)")
    op.execute("DROP TABLE occasion_vault_items")
