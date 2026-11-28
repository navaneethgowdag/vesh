# 06_WARDROBE_FEATURE_ANALYSIS.md

# TailorBird Wardrobe Feature & Taxonomy Audit — Forensic Report

**Source:** `backend/app/models/clothing.py`, `backend/app/core/clothing_taxonomy.py`, `backend/app/core/taxonomy.py`

---

## 1. Clothing Attributes — Stored vs Used

### Database columns (`backend/app/models/clothing.py`):

| Column | Type | Default | Nullable | Used by Rec? | Source |
|--------|------|---------|----------|-------------|--------|
| `name` | String(100) | — | No | Yes | User upload |
| `category` | String(50) | — | Yes (index) | Yes | AI predicted / user |
| `subcategory` | String(50) | — | Yes | Yes | AI predicted / user |
| `article_type` | String(80) | — | Yes | Partially | AI predicted |
| `master_category` | String(50) | — | Yes | Partially | AI predicted |
| `color` | String(50) | — | Yes (index) | Yes | AI predicted / user |
| `secondary_color` | String(50) | — | Yes | No | AI predicted |
| `pattern` | String(50) | 'Solid' | Yes | Partially | AI predicted |
| `material` | String(50) | — | Yes | Partially | AI predicted |
| `fit` | String(50) | 'Regular' | Yes | Yes | AI predicted / user |
| `brand` | String(100) | — | Yes | No | User |
| `size` | String(30) | — | Yes | No | User |
| `season` | String(50) | 'All-Season' | Yes | Yes | AI predicted / user |
| `seasons` | JSONB | — | Yes | Yes | AI predicted |
| `occasion` | String(50) | 'Casual Daily' | Yes | Yes | AI predicted / user |
| `usages` | JSONB | — | Yes | Yes | AI predicted / user |
| `attribute_confidence` | JSONB | — | Yes | Partially | AI predicted |
| `attribute_provenance` | JSONB | — | Yes | Partially | AI predicted / user |
| `is_favorite` | Boolean | False | No | Partially | User |

### Derived via `ClothingAnalysis.feature_vector` (JSONB):

| Attribute | Type | Source | Used by Rec? |
|-----------|------|--------|-------------|
| `formality` | Float | AI predicted / rule derived | Yes |
| `laundry_status` | String | System | Yes |
| `wear_count_since_wash` | Integer | System | Yes |
| `suitable_occasions` | list | Vault | Yes |
| `occasion_suitability_status` | String | Vault | Yes |
| `verified_attributes` | dict | AI predicted / user confirmed | Partially |

---

## 2. Attribute Provenance — Three Sources

### 1. AI-Predicted (EfficientNet-B0 9-head classifier)
**File:** `backend/app/core/clothing_taxonomy.py:normalize_extracted_attributes()`

9 attributes predicted:
- `articleType` — 86.12% top-1 accuracy
- `masterCategory` — 98.83% accuracy
- `subCategory` — 95.30% accuracy
- `gender` — 89.22% accuracy
- `usage` — 89.63% accuracy (macro_f1 0.4548 — poor per-class)
- `ageGroup` — 89.91% accuracy
- `pattern` — 83.87% accuracy (macro_f1 0.4759 — poor)
- `season` — 69.28% accuracy (macro_f1 0.6663 — moderate)
- `baseColour` — 61.59% accuracy (macro_f1 0.2707 — **poor**)

**Provenance tracking:** `attribute_source` dict (`model_predicted`, `user_confirmed`, `rule_derived`, `unknown`)

### 2. User-Confirmed
Via `ClothingCorrection` model. Confirmed attributes protected from overwrite by `merge_confirmed_attributes()` with `force_overwrite_confirmed=False`.

### 3. Rule-Derived
- `category_group` derived from category mapping
- `wear_tier` derived from name/subcategory keywords
- `formality` derived from category defaults
- `suitable_occasions` set manually or derived
| `wear_count` | Integer | 0 | No | Partially | System |