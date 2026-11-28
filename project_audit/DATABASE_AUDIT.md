# TailorBird — PostgreSQL Database Audit & Optimization Report

**Engine:** PostgreSQL on Neon  
**Driver / ORM:** Psycopg 3 (`postgresql+psycopg`) + SQLAlchemy 2  
**Alembic Head:** `w2m0936p7n5j` (verified synchronized against ORM models)  
**Total Tables in Live Schema:** 44 (42 active ORM tables, `alembic_version`, and 1 legacy table `profile_images`)

---

## 1. Schema Inventory & Table Classification

Counts below reflect both the **pre-audit baseline snapshot** (`db_inventory.json`) and **post-audit verification** (`verify_counts.py`, after running the full backend test suite and `VectorRepository` curated knowledge sync).

| Table | ORM Mapped | Pre-Test Rows | Post-Test Rows | Columns | Indexes | FKs | Size (Bytes) | Classification & Purpose |
|---|---|---|---|---|---|---|---|---|
| `alembic_version` | No | 1 | — | 1 | 0 | 0 | 24,576 | **Core Infra** — Alembic migration head (`w2m0936p7n5j`) |
| `users` | Yes | 9 | 243 | 13 | 5 | 1 | 114,688 | **Core** — User accounts & authentication (test runs added ephemeral test rows) |
| `user_identities` | Yes | — | — | 8 | 6 | 1 | 65,536 | **Core** — OAuth external identities (Google) |
| `user_preferences` | Yes | 1 | 86 | 12 | 1 | 1 | 49,152 | **Core** — Explicit onboarding & style preferences |
| `learned_preferences` | Yes | 1 | 123 | 15 | 1 | 1 | 180,224 | **Core** — Incremental feedback preference weights |
| `clothing` | Yes | 55 | 301 | 31 | 6 | 2 | 196,608 | **Core** — Wardrobe garments & multi-attribute metadata |
| `clothing_analysis` | Yes | 54 | 209 | 15 | 1 | 1 | 909,312 | **Core** — Feature vectors, batch state, processed media references |
| `clothing_predictions` | Yes | 56 | 101 | 11 | 2 | 2 | 286,720 | **Core** — Raw 9-head EfficientNet-B0 predictions |
| `clothing_corrections` | Yes | 755 | 768 | 9 | 2 | 2 | 270,336 | **Core** — User review decisions (`accepted`/`corrected`) for fine-tuning |
| `media_assets` | Yes | 56 | 104 | 19 | 10 | 1 | 262,144 | **Core** — Backblaze B2 object keys & integrity metadata |
| `upload_batches` | Yes | 8 | 18 | 10 | 2 | 1 | 98,304 | **Core** — Multi-image upload batch progress tracking |
| `background_jobs` | Yes | 83 | 107 | 10 | 2 | 1 | 425,984 | **Core** — Durable async job state & progress/logs |
| `outfits` | Yes | 88 | 175 | 8 | 1 | 1 | 98,304 | **Core** — Generated and user-curated outfits |
| `outfit_clothing` | Yes | 309 | 487 | 2 | 1 | 2 | 131,072 | **Core** — Outfit-to-garment association table |
| `recommendations` | Yes | 46 | 62 | 19 | 7 | 2 | 180,224 | **Core** — Daily outfit recommendations & 7-day history |
| `recommendation_feedback` | Yes | 1 | 5 | 6 | 6 | 2 | 122,880 | **Core** — Like/save/reject/wear signals |
| `daily_cloth_suggestions` | Yes | 9 | 19 | 14 | 4 | 1 | 229,376 | **Core** — Date-keyed daily outfit cache |
| `weekly_plans` | Yes | 6 | 16 | 9 | 2 | 1 | 57,344 | **Core** — Weekly 7-day planner headers & wardrobe fingerprint |
| `weekly_plan_days` | Yes | 42 | 112 | 9 | 3 | 2 | 237,568 | **Core** — Per-day outfit bindings, calendar links & rationales |
| `wear_history` | Yes | 0 | 0 | 13 | 4 | 2 | 90,112 | **Core** — Garment wear & laundry cycle logs |
| `calendar_events` | Yes | 1 | 31 | 27 | 10 | 3 | 196,608 | **Core** — Manual & synced calendar events + formality context |
| `google_calendar_connections` | Yes | 0 | — | 12 | 2 | 1 | 32,768 | **Core** — Encrypted Google Calendar OAuth tokens |
| `fashion_knowledge_documents` | Yes | 0 | 5 | 8 | 2 | 0 | 32,768 | **RAG** — Curated fashion editorial knowledge sources (auto-synced) |
| `fashion_knowledge_chunks` | Yes | 0 | 15 | 11 | 3 | 1 | 40,960 | **RAG** — Embedded styling chunks (`VectorRepository`) |
| `model_versions` | Yes | 0 | — | 16 | 2 | 1 | 32,768 | **ML Ops** — Personal & admin model version registry |
| `posts` | Yes | 0 | — | 7 | 5 | 2 | 57,344 | **Social (Active)** — Community feed & moments posts |
| `comments` | Yes | 0 | — | 6 | 4 | 2 | 49,152 | **Social (Active)** — Post comments |
| `likes` | Yes | 0 | — | 4 | 4 | 2 | 40,960 | **Social (Active)** — Post likes |
| `follows` | Yes | 0 | — | 4 | 4 | 2 | 40,960 | **Social (Active)** — User follow graph |
| `notifications` | Yes | 0 | — | 7 | 3 | 1 | 40,960 | **Social (Active)** — Activity notifications |
| `collections` | Yes | 0 | — | 6 | 2 | 1 | 32,768 | **Social (Active)** — Saved item collections |
| `saved` | Yes | 0 | — | 4 | 4 | 2 | 40,960 | **Social (Active)** — Saved posts/outfits |
| `polls` | Yes | 0 | — | 11 | 3 | 2 | 40,960 | **Social (Active)** — Outfit polls |
| `poll_options` | Yes | 0 | — | 4 | 1 | 1 | 16,384 | **Social (Active)** — Poll choices |
| `poll_votes` | Yes | 0 | — | 5 | 4 | 3 | 40,960 | **Social (Active)** — Poll votes |
| `user_blocks` | Yes | 0 | — | 4 | 3 | 2 | 32,768 | **Social (Active)** — User blocking |
| `communities` | Yes | 0 | — | 11 | 3 | 1 | 40,960 | **Feature-Gated** (`ENABLE_COMMUNITIES=False`) |
| `community_members` | Yes | 0 | — | 6 | 3 | 2 | 32,768 | **Feature-Gated** (`ENABLE_COMMUNITIES=False`) |
| `community_posts` | Yes | 0 | — | 9 | 4 | 4 | 49,152 | **Feature-Gated** (`ENABLE_COMMUNITIES=False`) |
| `conversations` | Yes | 0 | — | 7 | 1 | 1 | 24,576 | **Feature-Gated** (`ENABLE_MESSAGES=False`) |
| `conversation_participants` | Yes | 0 | — | 8 | 3 | 2 | 32,768 | **Feature-Gated** (`ENABLE_MESSAGES=False`) |
| `messages` | Yes | 0 | — | 9 | 3 | 2 | 40,960 | **Feature-Gated** (`ENABLE_MESSAGES=False`) |
| `clothing_images` | Yes | 0 | 0 | 10 | 3 | 2 | 40,960 | **Legacy BYTEA Compatibility** — Empty (`0` rows); superseded by `media_assets` + B2 |
| `profile_images` | No | 0 | 0 | 9 | 2 | 1 | 32,768 | **Orphaned Legacy BYTEA Table** — Empty (`0` rows), no longer in ORM |

---

## 2. Live Query Performance (`EXPLAIN ANALYZE` on Neon)

Measured directly against live Neon PostgreSQL for primary wardrobe user (`44` garments at time of capture):

| Query | Plan Node Type | Planning Time | Execution Time | Key Index Backing Query |
|---|---|---|---|---|
| `clothing` by `user_id` ordered by `created_at DESC LIMIT 50` | `Limit` | `0.099 ms` | `0.099 ms` | `idx_clothing_user_created` (`user_id`, `created_at`) |
| `recommendations` by `user_id` ordered by `created_at DESC LIMIT 50` | `Limit` | `0.103 ms` | `0.068 ms` | `idx_recommendations_user_created` (`user_id`, `created_at`) |
| `weekly_plans` by `user_id` ordered by `week_start_date DESC LIMIT 5` | `Limit` | `0.119 ms` | `0.051 ms` | `ix_weekly_plans_user_id` (`user_id`) |
| `background_jobs` by `user_id` ordered by `created_at DESC LIMIT 20` | `Limit` | `0.089 ms` | `0.117 ms` | `ix_background_jobs_user_id` (`user_id`) |

---

## 3. Observations & Safe Cleanup / Optimization Proposals (Do Not Auto-Drop)

1. **Test Database Isolation (High Priority Operational Fix):**  
   Several existing test modules import `SessionLocal()` directly against `.env` `DATABASE_URL`, inserting synthetic test records into the shared Neon database (`users` rose from 9 to 243 after the full suite ran). Configure a dedicated `TEST_DATABASE_URL` branch in Neon (or isolated SQLite/Docker PostgreSQL in CI) before production launch.
2. **Duplicate Indexes Observed on `recommendations`:**  
   Both `idx_recommendations_outfit_id` and `ix_recommendations_outfit_id` index `recommendations(outfit_id)`. Dropping the redundant single-column duplicate in a future minor Alembic migration saves write overhead.
3. **Reversible Legacy Table Cleanup Proposal (`profile_images`, `clothing_images`):**  
   Both `profile_images` (32 KB, 0 rows, not in ORM) and `clothing_images` (40 KB, 0 rows, legacy BYTEA fallback superseded by Backblaze B2 `media_assets`) are completely empty in Neon. **Not dropped automatically** to preserve rollback safety. Once `ClothingImageService` drops BYTEA read fallback support, apply via a reviewed Alembic migration:

```sql
-- Verify 0 rows first before any destructive DDL:
SELECT COUNT(*) FROM profile_images;
SELECT COUNT(*) FROM clothing_images;

-- Step 1 (Reversible Rename Window):
ALTER TABLE IF EXISTS profile_images RENAME TO _deprecated_profile_images;
ALTER TABLE IF EXISTS clothing_images RENAME TO _deprecated_clothing_images;

-- Step 2 (Final Drop in subsequent release after verifying zero queries):
-- DROP TABLE IF EXISTS _deprecated_profile_images;
-- DROP TABLE IF EXISTS _deprecated_clothing_images;
```
