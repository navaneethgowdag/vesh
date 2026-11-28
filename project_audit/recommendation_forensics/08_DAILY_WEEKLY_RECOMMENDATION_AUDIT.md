# 08_DAILY_WEEKLY_RECOMMENDATION_AUDIT.md

# TailorBird Daily & Weekly Recommendation Audit — Forensic Report

**Source:** `backend/app/services/recommendation_service.py`, `backend/app/services/weekly_planner_service.py`, `backend/app/api/routes/recommendations.py`

---

## 1. Daily Recommendation Runtime Path

### 1.1 Opens Home Page
**Frontend:** `Home.tsx` → `useApp()` → `loadActiveDailyFit()` → `api.recommendations.generate()` or `GET /recommendations/active`
**Backend:** `RecommendationService.get_active_recommendation()` → `recommendation_repository.get_by_id()` or `get_recent_history_window()`
**DB:** `recommendations` table, `outfits`, `clothing`
**Cache:** `SuggestionCacheRepository.get_daily_suggestion()` — checks `daily_cloth_suggestions` table or `learned_preferences.weather_scores` JSONB

### 1.2 Requests Daily Recommendation
**Frontend:** `DailyFit.tsx` → `handleSelectOccasion()` → `api.recommendations.generateAsync()`
**Backend:** `POST /api/v1/recommendations/generate-async` → `JobService.enqueue_recommendation_job()` → RQ queue → `process_daily_recommendation_job()`
**Or sync:** `POST /api/v1/recommendations/generate` → `RecommendationService.generate_recommendations()`

### 1.3 Refreshes Daily Recommendations
**Frontend:** `DailyFit.tsx` → `handleRegenerate()` → `regenerateDailyFit()` → `api.recommendations.generateAsync()` with `forceRegenerate: true`
**Backend:** `force_regenerate=True` bypasses cache check, generates new recommendation
**Cache invalidation:** `SuggestionCacheRepository.invalidate_user_caches()` on reject

### 1.4 Saves an Outfit
**Frontend:** `DailyFit.tsx` → `handleSaveOutfit()` → `api.saved.saveOutfit(outfit.id)`
**Backend:** Saved outfit service (separate from recommendation feedback)

---

## 2. Weekly Plan Runtime Path

### 2.1 Generates a Weekly Plan
**Frontend:** Weekly planner page → `api.planner.weekly.generate-async` → `POST /planner/weekly/generate-async`
**Backend:** `WeeklyPlannerService.generate_weekly_plan()`:
1. Batch-loads user, preferences, wardrobe (limit=300), laundry, wear history, calendar events
2. For each of 7 days: resolves occasion context, generates up to 5 candidates via `RecommendationService.generate_recommendations()`
3. Beam search (beam_width=4) selecting best combination across all 7 days
4. Applies rotation policy via `evaluate_candidate_rotation()`
5. Persists in single atomic transaction

**Timing:** ~372ms when plan exists in DB; longer when generating new plan

### 2.2 Regenerates a Weekly Plan
**Frontend:** `force_regenerate=True` → bypasses existing plan check
**Backend:** Same as generate, but `force_regenerate=True` skips the `get_or_generate_plan` early return

### 2.3 Regenerates a Single Day
**Frontend:** `WeeklyPlannerService.regenerate_day()` → `PATCH /planner/weekly/{plan_id}/days/{day_id}`
**Backend:** Re-runs recommendation for that day only, preserves other days, respects adjacent-day rotation

### 2.4 Edits a Weekly Plan
**Frontend:** `WeeklyPlannerService.update_day_outfit()` → manually sets outfit for a specific day
**Backend:** Direct outfit assignment, no recommendation generation
**DB:** `saved` table

### 1.5 Rejects an Outfit
**Frontend:** `DailyFit.tsx` → `handleNotMyStyle()` → `api.recommendations.sendFeedback(id, 'reject', 'not_my_style')`
**Backend:** `POST /api/v1/recommendations/feedback` → `FeedbackService.process_feedback()` → `recommendation_repository.save_feedback()`
**Cache:** `SuggestionCacheRepository.invalidate_user_caches(user_id)` on reject

### 1.6 Marks an Outfit as Worn
**Frontend:** `DailyFit.tsx` → `handleWearToday()` → `wearDailyFit()`
**Backend:** `POST /api/v1/recommendations/{id}/wear` → `RecommendationService.mark_outfit_as_worn()` → `record_wear()`
**DB:** `wear_history` table, increments `clothing.wear_count`
**Current state:** `wear_history` has 0 rows — no wear events recorded

---

## 3. Daily vs Weekly Coordination

| Aspect | Daily | Weekly | Coordinated? |
|--------|-------|--------|--------------|
| History window | 7 days | 14 days (recent_wears) | ⚠️ Different windows |
| Rotation policy | Applied per-candidate | Applied in beam search | ✅ Same service |
| Wardrobe fingerprint | Checked via cache | Checked via `wardrobe_fingerprint` | ✅ Same fingerprint function |
| Occasion resolution | Calendar sentiment or routine | Calendar sentiment or routine | ✅ Same logic |
| Weather | Per-request | 7-day forecast fetched once | ⚠️ Different granularity |
| Candidate generation | 1 (default) or limit | 5 per day | ⚠️ Different limits |
| Persistence | `recommendations` + `daily_cloth_suggestions` | `weekly_plans` + `weekly_plan_days` | ⚠️ Separate tables |
| Cache invalidation | On reject/wardrobe change | On wardrobe fingerprint change | ⚠️ Different triggers |

**Key coordination gaps:**
1. **Daily recommendations do NOT consult weekly plans** — `generate_recommendations()` does not check `weekly_plans` or `weekly_plan_days` for already-planned outfits
2. **Weekly plans consult daily recommendations** — weekly planner calls `generate_recommendations()` for each day, but does not pass previously generated daily recommendations as constraints
3. **Different history windows** — daily uses 7 days, weekly wear history uses 14 days
4. **No shared candidate pool** — daily and weekly generate candidates independently

---

## 4. Unused and Duplicated Implementations

| Implementation | File | Status | Notes |
|---------------|------|--------|-------|
| Main recommendation engine | `recommendation_service.py` | ACTIVE | Primary path |
| Weekly planner | `weekly_planner_service.py` | ACTIVE | Secondary path |
| ExtraTrees ranker | `extratrees_ranker_service.py` | ACTIVE (optional) | Loaded lazily, ~15.3s cold load |
| 3-ranker HistGradientBoosting | `recommendation_ml_service.py` | INACTIVE | Models not on disk |
| Daily fit legacy endpoint | `recommendations.py` line 312 | LEGACY | Separate from main path |
| Async recommendation | `recommendations.py` line 87 | ACTIVE | RQ enqueue |
| Daily suggestions cache | `suggestion_cache_repository.py` | ACTIVE | Dual-backend (PG + JSONB) |

---

## 5. Scoring Formula — Daily Recommendations

**`_score_candidate_deterministic()`** (line 2641):

| Component | Weight | Score Range |
|-----------|--------|-------------|
| Occasion Match | 25% | 0.05-0.99 |
| Category Balance | 20% | 0.0-1.0 |
| Color Harmony | 20% | 0.0-1.0 |
| Style Compatibility | 15% | 0.0-1.0 |
| Formality Alignment | 10% | 0.5-1.0 |
| Season Suitability | 5% | 0.0-1.0 |
| Preference/Rotation | 5% | 0.0-1.0 |

**Total:** Weighted sum, clamped to [0.55, 0.99]

**Repetition penalty:** -0.10 if any garment was recently recommended

**ExtraTrees scoring:** Optional, applied after deterministic scoring via `extratrees_ranker_service.predict_candidate_scores()`

---

## 6. Scoring Formula — Weekly Plan

Weekly plan scoring is done in beam search:
- Each candidate's `score` (from `generate_recommendations()`) minus `rot_pen` (rotation penalty)
- Beam search maximizes cumulative score across 7 days
- Preserved (accepted/worn) days get score +1.0 bonus