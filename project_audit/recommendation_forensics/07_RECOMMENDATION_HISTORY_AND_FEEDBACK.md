# 07_RECOMMENDATION_HISTORY_AND_FEEDBACK.md

# TailorBird Recommendation History & Feedback Audit — Forensic Report

**Source:** `backend/app/models/recommendation.py`, `backend/app/models/recommendation_feedback.py`, `backend/app/models/wear_history.py`, `backend/app/repositories/recommendation_repository.py`, `backend/app/services/rotation_policy_service.py`

---

## 1. How Recommendations Are Recorded

**`recommendations` table** (`backend/app/models/recommendation.py`):
- Each row = ONE generated outfit recommendation
- `outfit_id` FK to `outfits` table (the actual garments)
- `shown_to_user` Boolean — whether the recommendation was actually displayed
- `viewed_at` DateTime — when first viewed
- `outfit_fingerprint` String — order-independent hash of garment IDs
- `item_ids` JSONB — array of garment ID strings
- `target_date` Date — date the recommendation is for
- `recommendation_score` Float — score (0.55-0.99 from deterministic scoring)
- `model_version` String — which model/scoring method produced it
- `db_status` String — 'active', 'no_items', 'stale', 'partial_outfit', 'reused'

**Key distinction:** A `recommendations` row = GENERATED, not necessarily DISPLAYED. `shown_to_user` flag distinguishes them.

---

## 3. Feedback Types

**`recommendation_feedback` table** (`backend/app/models/recommendation_feedback.py`):
- `action` String(20): view, like, save, wear, reject, skip
- `feedback_value` Float: encoded from reason (-1.0 to -7.0)
- `reason` property: decoded from feedback_value

**REASON_TO_VALUE mapping:**
| Reason | Value |
|--------|-------|
| not_my_style | -2.0 |
| dont_like_colors | -3.0 |
| too_formal | -4.0 |
| too_casual | -5.0 |
| not_suitable_for_occasion | -6.0 |
| prefer_different | -7.0 |
| general | -1.0 |

**Feedback flow:**
1. User submits via `POST /api/v1/recommendations/feedback`
2. `FeedbackService.process_feedback()` validates and saves
3. `RecommendationRepository.save_feedback()` deduplicates (5-minute window)
4. `PersonalizationService.record_feedback()` updates learned preferences
5. On `reject`, `SuggestionCacheRepository.invalidate_user_caches()` clears cache

---

## 2. Impression vs Display Tracking

**Impressions:** Tracked via `recommendations.shown_to_user` Boolean + `viewed_at` timestamp
- `mark_shown()` in `recommendation_repository.py` sets `shown_to_user=True` and `viewed_at=now`
- Called from `get_active_recommendation()` API endpoint and job status polling
- **No separate impressions table** — impression is a binary flag on the recommendation row

**Critical gap:** No way to track how many times a recommendation was displayed (impression count). Binary: shown or not shown.

---

## 4. Wear Tracking

**`wear_history` table** (`backend/app/models/wear_history.py`):
- **ROW COUNT: 0** — No confirmed wear events recorded
- `outfit_id` FK to `outfits`, `worn_at` DateTime, `user_rating` Integer

**Critical gap:** With 0 rows in `wear_history`, there is NO data on which outfits were actually worn.

---

## 5. Rotation & Repetition Policy

**`rotation_policy_service.py`** — 7-day history window with role-aware cooldowns:

**Default rotation policy:**
| Role | Avoid Consecutive | Cooldown Days |
|------|-------------------|---------------|
| primary_top | Yes | 2 |
| primary_bottom | Yes | 2 |
| one_piece | Yes | 2 |
| reusable_layer | No | 0 |
| footwear | No | 0 |
| accessory | No | 0 |

**`evaluate_candidate_rotation()` checks:**
1. Exact same outfit on consecutive days → rejected
2. Same outfit within 2-3 days → soft penalty (0.16 for 2 days, 0.10 for 3 days)
3. Primary garment worn/planned yesterday/tomorrow → penalty
4. Primary garment worn/planned 2 days ago/ahead → penalty
5. Outerwear on consecutive days → tiny penalty (0.02)
6. Footwear/accessories → no penalty (reuse permitted)

---

## 6. History Window

**`RECOMMENDATION_HISTORY_WINDOW_DAYS = 7`** (`backend/app/core/config.py` line 164)

**`RecommendationRepository.get_recent_history_window()`** (line 83):
- Filters by `created_at >= cutoff_dt` (7 days before reference_date)
- Eagerly loads `outfit.clothing_items` and `feedback`

**`_analyze_recommendation_history()`** in `recommendation_service.py` (line 160):
- Separates `shown_to_user` from unviewed recommendations
- Unviewed recommendations are NEVER treated as worn or negative
- Recency weight: `1.0 / (1.0 + 0.35 * days_ago)`

---

## 7. Violations of Stated Policy

| Requirement | Status |
|-------------|--------|
| Previous 7 rolling days of history | ✅ Implemented |
| Two-day cooldown for main garments | ✅ Implemented |
| Tops and bottoms as main garments | ✅ Implemented |
| Shoes and accessories may repeat | ✅ Implemented |
| Outerwear may repeat | ✅ Implemented |
| Exact outfit combinations not repeat within 7 days | ⚠️ Partial — only consecutive days + 2-3 day soft penalty |
| Generated but unseen not counted as impressions | ✅ Implemented |
| Only displayed = impressions | ✅ Implemented |
| Only confirmed wear updates wear counts | ✅ Implemented |
| Controlled reuse for limited wardrobe | ✅ Implemented |

**Notable gap:** The exact outfit combination repeat check only looks at consecutive days (yesterday/tomorrow) plus a 2-3 day soft penalty. It does NOT enforce "no exact repeat within 7 days when alternatives exist."