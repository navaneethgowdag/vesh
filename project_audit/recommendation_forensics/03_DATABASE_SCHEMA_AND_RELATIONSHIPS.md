# 03_DATABASE_SCHEMA_AND_RELATIONSHIPS.md

# TailorBird Database Schema & Relationships — Forensic Audit

**Source:** `backend/app/models/` (SQLAlchemy 2.0 ORM models)  
**Database:** PostgreSQL on Neon (44 tables, Alembic head `w2m0936p7n5j`)  
**Row counts** from `project_audit/DATABASE_AUDIT.md` (approximate, post-test-run)

---

## 1. Recommendation-Relevant Tables

| Table | Purpose | Columns | Indexes | FKs | Row Count | Actively Used |
|-------|---------|---------|---------|-----|-----------|---------------|
| `users` | User accounts & auth | 13 | 5 | 1 | 243 | Yes |
| `user_preferences` | Explicit onboarding preferences | 12 | 1 | 1 | 86 | Yes |
| `learned_preferences` | Learned preference weights from feedback | 15 | 1 | 1 | 123 | Yes |
| `clothing` | Wardrobe garments & attributes | 31 | 6 | 2 | 301 | Yes |

---

## 2. Key Table Schemas

### `recommendations` (`backend/app/models/recommendation.py` lines 9-40)
```sql
id UUID PK
user_id UUID FK→users.id (NOT NULL, index)
outfit_id UUID FK→outfits.id (nullable, index)
temperature Float (nullable)
feels_like_temperature Float (nullable)
humidity Float (nullable)
weather_condition String(100) (nullable)
rain_probability Float (nullable)
occasion String(100) (nullable)
season String(100) (nullable)
recommendation_score Float (nullable)
model_version String(100) DEFAULT 'deterministic-v1'
target_date Date (nullable, index)
shown_to_user Boolean DEFAULT FALSE (NOT NULL)

### `clothing` (`backend/app/models/clothing.py`)
```sql
id UUID PK
user_id UUID FK→users.id (NOT NULL, index)
name String(100) NOT NULL
category String(50) (nullable, index)
subcategory String(50) (nullable)
article_type String(80) (nullable)
master_category String(50) (nullable)
color String(50) (nullable, index)
secondary_color String(50) (nullable)
pattern String(50) DEFAULT 'Solid'
material String(50) (nullable)
fit String(50) DEFAULT 'Regular'
brand String(100) (nullable)
size String(30) (nullable)
season String(50) DEFAULT 'All-Season'
seasons JSONB (nullable)
occasion String(50) DEFAULT 'Casual Daily'
usages JSONB (nullable)
attribute_confidence JSONB (nullable)
attribute_provenance JSONB (nullable)
classification_status String(40) DEFAULT 'pending'
attribute_confirmation_status String(40) DEFAULT 'pending'
classifier_version String(50) (nullable)
image_url String(1024) (nullable)
media_asset_id UUID FK→media_assets.id (nullable, index)
description Text (nullable)
is_favorite Boolean DEFAULT FALSE
wear_count Integer DEFAULT 0
created_at, updated_at DateTime

Laundry/wear tracking via ClothingAnalysis.feature_vector JSONB:
  laundry_status, wear_count_since_wash, last_worn_on, available_from,
  max_wears_override, wash_days_override
```

### `user_preferences` (`backend/app/models/user_preference.py`)
```sql
id UUID PK
user_id UUID FK→users.id (UNIQUE, NOT NULL, index)
preferred_styles JSONB DEFAULT []
preferred_colors JSONB DEFAULT []
preferred_categories JSONB DEFAULT []
preferred_fits JSONB DEFAULT []
preferred_patterns JSONB DEFAULT []
preferred_materials JSONB DEFAULT []
preferred_occasions JSONB DEFAULT []
preferred_seasons JSONB DEFAULT []
created_at, updated_at DateTime

Extended via preferred_fits JSONB property bag:
  lifestyle_occupation, weekly_routine, shopping_preferences,
  recommendation_settings (comfort_priority, familiar_vs_new,
  repeat_frequency, variety_preference), avoided_colors, disliked_styles,
  onboarding_completed
```

### `learned_preferences` (`backend/app/models/learned_preference.py`)
```sql
id UUID PK
user_id UUID FK→users.id (UNIQUE, NOT NULL)
style_scores JSONB DEFAULT {}
color_scores JSONB DEFAULT {}
category_scores JSONB DEFAULT {}
fit_scores JSONB DEFAULT {}
pattern_scores JSONB DEFAULT {}
material_scores JSONB DEFAULT {}
occasion_scores JSONB DEFAULT {}
season_scores JSONB DEFAULT {}
weather_scores JSONB DEFAULT {}  -- also stores _daily_cloth_suggestions cache
confidence_score Float DEFAULT 0.1
interaction_count Integer DEFAULT 0
created_at, updated_at DateTime
```
viewed_at DateTime (nullable)
outfit_fingerprint String(256) (nullable, index)
item_ids JSONB (nullable)
db_status String(30) DEFAULT 'active'
created_at DateTime (NOT NULL, index)

Indexes: idx_recommendations_user_created, idx_recommendations_user_occasion_created, idx_recommendations_outfit_id
```

### `recommendation_feedback` (`backend/app/models/recommendation_feedback.py`)
```sql
id UUID PK
user_id UUID FK→users.id (NOT NULL, index)
recommendation_id UUID FK→recommendations.id (NOT NULL, index)
action String(20) NOT NULL (view, like, save, wear, reject, skip)
feedback_value Float (nullable)
created_at DateTime (NOT NULL, index)

REASON_TO_VALUE: not_my_style:-2.0, dont_like_colors:-3.0, too_formal:-4.0,
too_casual:-5.0, not_suitable_for_occasion:-6.0, prefer_different:-7.0, general:-1.0
```

### `wear_history` (`backend/app/models/wear_history.py`)
```sql
id UUID PK
user_id UUID FK→users.id (NOT NULL, index)
outfit_id UUID FK→outfits.id (nullable, index)
worn_at DateTime (NOT NULL, index)
temperature, feels_like_temperature, humidity, rain_probability Float (nullable)
weather_condition, occasion, season String(100) (nullable)
user_rating Integer (nullable)
created_at DateTime (NOT NULL)

ROW COUNT: 0 — No confirmed wear events recorded in the database.
```

### `weekly_plans` (`backend/app/models/weekly_plan.py`)
```sql
id UUID PK
user_id UUID FK→users.id (NOT NULL, index)
week_start_date Date (NOT NULL, index)
week_end_date Date (NOT NULL)
status String(50) DEFAULT 'active'
wardrobe_fingerprint String(64) (nullable)
weather_city String(120) (nullable)
created_at, updated_at DateTime

Relationship: days → WeeklyPlanDay (cascade all, delete-orphan)
```

### `weekly_plan_days` (`backend/app/models/weekly_plan.py`)
```sql
id UUID PK
weekly_plan_id UUID FK→weekly_plans.id (NOT NULL, index)
plan_date Date (NOT NULL, index)
outfit_id UUID FK→outfits.id (nullable, index, ON DELETE SET NULL)
calendar_event_id UUID (nullable)
status String(50) DEFAULT 'planned'
recommendation_explanation Text (nullable, JSON payload)
```
| `clothing_analysis` | Feature vectors, AI predictions, provenance | 15 | 1 | 1 | 209 | Yes |
| `clothing_predictions` | Raw EfficientNet-B0 9-head predictions | 11 | 2 | 2 | 101 | Yes |
| `outfits` | Generated and user-curated outfits | 8 | 1 | 1 | 175 | Yes |
| `outfit_clothing` | Outfit-to-garment many-to-many | 2 | 1 | 2 | 487 | Yes |
| `recommendations` | Daily recommendations + 7-day history | 19 | 7 | 2 | 62 | Yes |
| `recommendation_feedback` | Like/save/reject/wear/skip signals | 6 | 6 | 2 | 5 | Yes |
| `daily_cloth_suggestions` | Date-keyed daily outfit cache | 14 | 4 | 1 | 19 | Yes |
| `weekly_plans` | Weekly 7-day plan headers | 9 | 2 | 1 | 16 | Yes |
| `weekly_plan_days` | Per-day outfit bindings | 9 | 3 | 2 | 112 | Yes |
| `wear_history` | Confirmed wear events | 13 | 4 | 2 | **0** | Code exists, no data |
| `calendar_events` | Calendar events for occasion context | 27 | 10 | 3 | 31 | Yes |

---

## 3. Entity Relationship Diagram (Mermaid)

```mermaid
erDiagram
    users ||--o{ user_preferences : owns
    users ||--o{ learned_preferences : owns
    users ||--o{ clothing : owns
    users ||--o{ outfits : owns
    users ||--o{ recommendations : owns
    users ||--o{ recommendation_feedback : owns
    users ||--o{ wear_history : owns
    users ||--o{ weekly_plans : owns
    users ||--o{ calendar_events : owns
    
    clothing ||--o{ outfit_clothing : belongs_to
    outfits ||--o{ outfit_clothing : contains
    outfits ||--o{ recommendations : generates
    outfits ||--o{ wear_history : worn_in
    
    recommendations ||--o{ recommendation_feedback : receives
    recommendations }o--|| outfits : references
    
    weekly_plans ||--o{ weekly_plan_days : contains
    weekly_plan_days }o--|| outfits : references
    
    clothing_analysis ||--|| clothing : analyzes
    clothing_predictions ||--|| clothing : predicts
```

---

## 4. Schema Observations

1. **`wear_history` has 0 rows** — Wear event tracking code exists but no data recorded.
2. **`recommendation_feedback` has only 5 rows** — Extremely sparse feedback. Insufficient for collaborative filtering.
3. **`outfit_clothing` is a pure association table** — No role, position, or confidence score attributes.
4. **`recommendations.item_ids` is JSONB** — Denormalized from `outfit_clothing` association table.
5. **`learned_preferences.weather_scores` doubles as cache** — Also stores `_daily_cloth_suggestions` key-value pairs.
6. **No `impressions` table** — Impression tracking via `recommendations.shown_to_user` Boolean + `viewed_at`.
7. **`clothing.seasons` (JSONB) vs `clothing.season` (String)** — Dual season storage.
8. **`clothing.usages` (JSONB)** — Multi-label usage storage.
9. **`clothing.attribute_confidence` and `attribute_provenance` (JSONB)** — Per-attribute confidence and source tracking.