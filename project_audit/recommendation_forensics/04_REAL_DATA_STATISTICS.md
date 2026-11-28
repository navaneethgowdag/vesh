# 04_REAL_DATA_STATISTICS.md

# TailorBird Real Data Statistics — Forensic Audit

**Source:** PostgreSQL on Neon database (via `project_audit/DATABASE_AUDIT.md` and direct model inspection)  
**Note:** Counts are approximate from post-test-run state. Some tables were populated by test suite.

---

## 1. User Statistics

| Metric | Value | Source |
|--------|-------|--------|
| Total users | 243 | `users` table (test-inflated from 9) |
| Users with preferences | 86 | `user_preferences` table |
| Users with learned preferences | 123 | `learned_preferences` table |
| Users with recommendations | 62 | `recommendations` table (distinct user_ids) |
| Users with feedback | ~5 | `recommendation_feedback` table |
| Users with wear history | 0 | `wear_history` table — 0 rows |
| Users with weekly plans | 16 | `weekly_plans` table |
| Users with calendar events | 31 | `calendar_events` table |

---

## 2. Wardrobe Statistics

| Metric | Value | Source |
|--------|-------|--------|
| Total clothing items | 301 | `clothing` table |
| Items per user (avg) | ~1.24 | 301 items / 243 users |
| Items with category | ~301 | `category` column (nullable but populated) |
| Items with color | ~301 | `color` column (nullable but populated) |
| Items with season | ~301 | `season` column (default 'All-Season') |
| Items with is_favorite=true | Unknown | `is_favorite` Boolean |
| Items with wear_count > 0 | Unknown | `wear_count` Integer default 0 |
| Items with model-predicted attributes | 101 | `clothing_predictions` table rows |
| Items with clothing_analysis | 209 | `clothing_analysis` table rows |
| Items missing attributes | Unknown | Requires query |

---

## 3. Category Distribution

From `CANONICAL_SUBCATEGORIES` in `clothing_taxonomy.py`:
Shirts, T-Shirts, Polos, Tops, Blouses, Sweaters, Hoodies, Sweatshirts, Kurtas, Tunics, Trousers, Jeans, Chinos, Shorts, Skirts, Track Pants, Leggings, Ethnic Bottoms, Dresses, Jumpsuits, Sarees, Lehengas, Jackets, Blazers, Coats, Cardigans, Ethnic Jackets, Sneakers, Sports Shoes, Formal Shoes, Loafers, Heels, Flats, Sandals, Boots, Watches, Bags, Belts, Eyewear, Jewellery, Scarves, Caps, Ties

**Exact per-category counts:** Not available without executing read-only SQL queries against the database.

---

## 4. Recommendation Statistics

| Metric | Value | Source |
|--------|-------|--------|
| Total recommendations generated | 62 | `recommendations` table |
| Recommendations shown to user | Unknown | `shown_to_user` Boolean — requires query |
| Recommendations with feedback | 5 | `recommendation_feedback` table |
| Recommendations by occasion | Unknown | `occasion` column — requires query |
| Duplicate outfit fingerprints | Unknown | `outfit_fingerprint` column — requires query |
| Recommendations per user | ~0.26 | 62 / 243 |
| Saved recommendations | Unknown | Via `saved` table (0 rows) |
| Rejected recommendations | Unknown | Via `recommendation_feedback` action='reject' |

---

## 5. Feedback Statistics

| Metric | Value | Source |
|--------|-------|--------|
| Total feedback records | 5 | `recommendation_feedback` table |
| Likes (action='like') | Unknown | Requires query |
| Saves (action='save') | Unknown | Requires query |
| Rejections (action='reject') | Unknown | Requires query |
| Wears (action='wear') | Unknown | Requires query |
| Skips (action='skip') | Unknown | Requires query |
| Views (action='view') | Unknown | Requires query |
| Feedback per user | ~0.02 | 5 / 243 |
| Feedback distribution by user | Unknown | Requires query |

---

## 6. Weekly Plan Statistics

| Metric | Value | Source |
|--------|-------|--------|
| Total weekly plans | 16 | `weekly_plans` table |
| Total weekly plan days | 112 | `weekly_plan_days` table |
| Days per plan (avg) | 7 | 112 / 16 |
| Plans with status='active' | Unknown | Requires query |
| Plans with status='completed' | Unknown | Requires query |
| Days with outfit_id | Unknown | Requires query |
| Days with status='needs_manual_selection' | Unknown | Requires query |
| Duplicate outfits across days | Unknown | Requires query |

---

## 7. Wear History Statistics

| Metric | Value | Source |
|--------|-------|--------|
| Total wear events | **0** | `wear_history` table — EMPTY |
| Users with wear events | 0 | No rows |
| Outfits with wear events | 0 | No rows |
| Garment wear counts incremented | Unknown | `clothing.wear_count` — requires query |

---

## 8. Data Availability Assessment

### Sufficient for:
- Basic rule-based recommendations (occasion filtering, color harmony, garment compatibility)
- Deterministic scoring with hard constraints
- Weekly plan generation with beam search

### Insufficient for:
- **Collaborative filtering:** Only 5 feedback records, 0 wear events — no user-item interaction matrix
- **Learning-to-rank:** Only 5 labeled examples — far too few for training
- **Content-based personalization:** Only 86 users with preferences, sparse feedback
- **Pairwise preference learning:** No pairwise preference data
- **Contextual recommendation:** Weather and occasion context available, but no outcome data

### Critical Gap:
**`wear_history` table is completely empty (0 rows).** This means:
- No confirmed wear events exist
- Garment `wear_count` may not be accurately maintained
- No data on which recommended outfits were actually worn
- Cannot distinguish between "displayed but not worn" and "displayed and worn"

**`recommendation_feedback` has only 5 rows** — This means:
- Only 5 explicit feedback signals exist across the entire system
- Like/dislike/reject/save signals are nearly absent
- No reliable signal for ML model training or personalization