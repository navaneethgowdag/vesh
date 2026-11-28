# 05_USER_PREFERENCE_ANALYSIS.md

# TailorBird User Preference & Onboarding Analysis — Forensic Audit

**Source:** `backend/app/models/user_preference.py`, `backend/app/models/learned_preference.py`

---

## 1. Preference Fields — Complete Inventory

### Stored in `user_preferences` table:

| Column | Type | Default | Nullable | Used by Rec? |
|--------|------|---------|----------|-------------|
| `preferred_styles` | JSONB list | [] | No | Yes |
| `preferred_colors` | JSONB list | [] | No | Yes |
| `preferred_categories` | JSONB list | [] | No | Partially |
| `preferred_fits` | JSONB list | [] | No | Yes |
| `preferred_patterns` | JSONB list | [] | No | No |
| `preferred_materials` | JSONB list | [] | No | Partially |
| `preferred_occasions` | JSONB list | [] | No | Yes |
| `preferred_seasons` | JSONB list | [] | No | Yes |

### Extended via `preferred_fits` JSONB property bag:

| Field | Type | Used by Rec? |
|-------|------|-------------|
| `lifestyle_occupation` | dict | Yes — occasion inference |
| `weekly_routine` | list | Yes — weekday occasion |

---

## 2. Preference Usage Analysis

### Preferences ACTUALLY used in recommendation code:

1. **`preferred_styles`** — Used in `_compute_style_compatibility_score()` and `recommendation_ml_service.extract_user_profile_features()`
2. **`preferred_colors`** — Used in `_compute_preference_rotation_bonus()` and ML `preferred_colors` feature
3. **`preferred_occasions`** — Used in occasion resolution and ML `selected_occasions` feature
4. **`preferred_fits`** (via `fits` property) — Used in `_compute_preference_rotation_bonus()` and ML `selected_fits` feature
5. **`lifestyle_occupation`** — Used in occasion inference (student→College, working_professional→Office)
6. **`weekly_routine`** — Used in `_resolve_routine_context()` for weekday occasion resolution
7. **`recommendation_settings.comfort_priority`** — Used in comfort scoring (`comfort_match` feature)
8. **`avoided_colors`** (via `disliked_colors` property) — Used in ML feature, NOT in deterministic scoring
9. **`disliked_styles`** (via `disliked_styles` property) — Used in ML feature, NOT in deterministic scoring

### Preferences COLLECTED but IGNORED by recommendation code:

1. **`preferred_patterns`** — Stored but never queried in recommendation path
2. **`preferred_materials`** — Stored but only indirectly used via comfort scoring
3. **`shopping_preferences.budget_tier`** — Used in ML feature but not in deterministic scoring
4. **`shopping_preferences.preferred_categories`** — Used in ML feature but not in deterministic scoring
5. **`gender`** — Stored but not used
6. **`country`** — Stored but not used
7. **`date_of_birth`** — Stored but not used
8. **`budget_preference`** — Stored but not directly used
9. **`recommendation_settings.familiar_vs_new`** — Defined but NOT actively used
10. **`recommendation_settings.repeat_frequency`** — Defined but NOT actively used
11. **`recommendation_settings.variety_preference`** — Defined but NOT actively used
| `shopping_preferences` | dict | Partially — budget tier |
| `recommendation_settings` | dict | Yes — comfort_priority |
| `avoided_colors` | list | Yes — ML only |
| `disliked_styles` | list | Yes — ML only |
| `onboarding_completed` | bool | No |
| `gender` | string | No |
| `budget_preference` | string | Partially |
| `country` | string | No |
| `date_of_birth` | string | No |

### Stored in `learned_preferences` table:

| Column | Type | Used by Rec? |
|--------|------|-------------|
| `style_scores` | JSONB dict | No — not queried |
| `color_scores` | JSONB dict | No — not queried |
| `category_scores` | JSONB dict | No — not queried |
| `occasion_scores` | JSONB dict | No — not queried |
| `weather_scores` | JSONB dict | Partially — cache only |
| `confidence_score` | Float | No — not queried |
| `interaction_count` | Integer | No — not queried |

---

## 3. Preference Data Quality Issues

### Issue 1: `disliked_colors` reads from wrong field
**File:** `backend/app/models/user_preference.py`, lines 37-44
```python
@property
def disliked_colors(self):
    if isinstance(self.preferred_fits, dict):
        return self.preferred_fits.get("avoided_colors", [])
    return []
```
**Problem:** `disliked_colors` reads from `preferred_fits.avoided_colors`, not a dedicated column.

### Issue 2: `disliked_styles` reads from wrong field
**File:** `backend/app/models/user_preference.py`, lines 47-50
```python
@property
def disliked_styles(self):
    if isinstance(self.preferred_fits, dict):
        return self.preferred_fits.get("disliked_styles", [])
    return []
```
**Problem:** Same property bag pattern for `disliked_styles`.

### Issue 3: `preferred_fits` is overloaded property bag
The `preferred_fits` JSONB column stores: garment fits, lifestyle/occupation, weekly routine, shopping preferences, recommendation settings, avoided colors, disliked styles, onboarding status, gender, avatar, styling preference, budget, country, language, DOB.

**Problem:** No type safety, no validation, difficult to query, no migration path.

### Issue 4: `comfort_priority` type inconsistency
**File:** `backend/app/models/user_preference.py`, lines 73-84
Returns 0.8, 0.3, or 0.5 depending on string matching — inconsistent typing.

### Issue 5: `personalization_enabled` defaults to True with no opt-out
Reads from `preferred_fits` but no UI or API to toggle it.

---

## 4. Preference Field Distribution

Exact distributions not available without executing read-only SQL queries against the database. Null percentages and value distributions for all preference fields require direct database inspection.

---

## 5. Ambiguities and Inconsistencies

1. **`disliked_colors` vs `avoided_colors`** — Two names for the same concept, stored in `preferred_fits.avoided_colors`, exposed via `disliked_colors` property.
2. **`preferred_styles` vs `disliked_styles`** — `preferred_styles` is a top-level column; `disliked_styles` is nested in `preferred_fits`. Inconsistent storage pattern.
3. **`preferred_occasions` vs `selected_occasions`** — Column is `preferred_occasions`; ML service reads `user_pref.occasions` (different attribute name).
4. **`comfort_priority` type inconsistency** — Can be float or string depending on input parsing.
5. **No `disliked_occasions` field** — Users can specify preferred occasions but not avoided ones.
6. **No `size_preference` field** — Size data exists on clothing items but no user size preference stored.
7. **`repeat_frequency` and `variety_preference` defined but unused** — In recommendation settings but not referenced in deterministic scoring.