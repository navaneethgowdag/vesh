# TailorBird — Repository Cleanup Report

**Audit Date:** 2026-11-27  
**Total Disk Space Reclaimed:** **83,088,522 bytes (79.24 MB)** across **17 verified files** and **1 empty root directory (`ai_models/`)**

---

## 1. Files Deleted (Verified Unused, Duplicate, or Abandoned)

| Deleted Path | Size (Bytes) | Verification & Rationale |
|---|---:|---|
| `backend/artifacts/tailorbird_preference_model.joblib` | 78,490,281 | Legacy pickled preference model superseded by ExtraTrees `tailorbird_recommendation_system/models/recommendation_model.joblib` (its removal is also required by `test_legacy_recommendation_models_removed`) |
| `ai_models/u2netp.onnx` (plus empty `ai_models/` dir) | 4,574,861 | Exact byte-for-byte duplicate (`sha256` prefix `309c8469258d`) of `backend/ai_models/u2netp.onnx`; backend resolves `backend/ai_models/` first and `render.yaml` deploys with `rootDir: backend` |
| `full_user_prompt.md` | 17,494 | Temporary session prompt text dump in workspace root |
| `latest_user_prompt.txt` | 4,170 | Temporary session prompt text dump in workspace root |
| `frontend/_sw.txt` | 1,022 | Temporary CLI output capture |
| `frontend/frontend.log` | 406 | Temporary local log file |
| `frontend/build.log` | 232 | Temporary build log capture |
| `backend/_chk.txt` | 56 | Temporary CLI check output |
| `backend/audit_codebase_keywords.py` | 0 | Empty 0-byte leftover script |
| `backend/check_perms.py` | 0 | Empty 0-byte leftover script |
| `backend/check_schema_privs.py` | 0 | Empty 0-byte leftover script |
| `backend/compare_models_with_db.py` | 0 | Empty 0-byte leftover script |
| `backend/inspect_neon_schema.py` | 0 | Empty 0-byte leftover script |
| `backend/test_import.py` | 0 | Empty 0-byte leftover script |
| `backend/test_owner.py` | 0 | Empty 0-byte leftover script |
| `backend/tests/test_production_health_and_root.py` | 0 | Empty 0-byte test placeholder |
| `backend/tests/test_production_login_and_cors.py` | 0 | Empty 0-byte test placeholder |

---

## 2. Frontend Code-Level Dead Import Cleanup

- Cleaned 4 unused lazy/eager page imports in `frontend/src/App.tsx` (`Explore`, `Saved`, `Inbox`, `CommunityDetail`) whose routes already redirect via `<Navigate ... replace />`. Verified clean compilation with `npm --prefix frontend run build` (`tsc -b && vite build`, exit code 0).

---

## 3. Preserved Critical Assets & Safety Exclusions

The following paths were explicitly inspected and **preserved untouched**:
- `backend/.env` and environment/credential configs.
- `backend/artifacts/best_model.pt` (17,775,241 B) & `backend/artifacts/class_mappings.json` (active 9-head EfficientNet-B0 checkpoint).
- `backend/artifacts/recommendation/current_production_model.json` (1,020 B) & `backend/artifacts/recommendation/versions/v1.0.0/` (inspected non-empty model registry).
- `backend/ai_models/*` (active quantized CLIP ONNX models, tokenizer, taxonomy embeddings, `u2netp.onnx`).
- `tailorbird_recommendation_system/` (active ExtraTrees ranker `recommendation_model.joblib`, metadata, evaluation reports).
- `database/` and `.venv/`.
- Unmodified historical frontend files (`Explore.tsx`, `Saved.tsx`, `Moments.tsx`) left in place where sub-module/type string references existed to avoid breaking active imports or historical references.

---

## 4. Database Cleanup Proposal (Not Auto-Executed)

See [DATABASE_AUDIT.md](file:///c:/Users/user%202/Desktop/ai-wardrobe/project_audit/DATABASE_AUDIT.md) for the reversible two-step SQL rename/drop proposal covering empty legacy tables `profile_images` (0 rows, not mapped in ORM) and `clothing_images` (0 rows, legacy BYTEA fallback).
