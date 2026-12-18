# Changelog

## [4.1.0] - 2026-12-18 — Responsive Wardrobe & Background Processing

### Added
- **Inline Batch Upload Activity (`InlineBatchActivity.tsx`)**: Non-blocking inline progress section in My Wardrobe showing real-time processed/remaining counts, indeterminate/actual progress bar, collapsible state, failed item retry, and automatic collapse on completion.
- **Global Background Batch Dock (`BatchProgressDock.tsx`)**: Persistent floating status card when navigating away from My Wardrobe, with automatic `refreshWardrobe()` synchronization as items finish.
- **Bulk Garment Selection & Deletion**: Multi-select mode (`Select Items`, `Select All`, `Clear`, inline 2-step confirmation) in My Wardrobe, Pending Review, and Occasion Vault, backed by `POST /api/v1/wardrobe/bulk-delete` with per-item ownership checks and partial-failure reporting.
- **Expanded Occasion Extraction & Weather Profile**: Full canonical occasion selection during single and batch uploads (`AddClothingModal.tsx`, `BatchUploadModal.tsx`) and hourly activity-window weather profile integration (`weather_profile_service.py`).

### Changed & Optimized
- **Parallel Initial Load**: `AppContext.refreshData()` fires `auth.getMe()` and `wardrobe.list()` concurrently via `Promise.allSettled`.
- **Card Overflow Menu**: Moved individual garment deletion out of image hover overlays into a clean `MoreVertical` (`...`) action menu with inline confirmation (`ClothingCard.tsx`).
- **Landing Page & Classification**: Added smooth GPU-composited horizontal scroll story, 4-image story panels, and excluded `"Bra"` from `article_type` / `sub_category` feature extraction and attribute options.
