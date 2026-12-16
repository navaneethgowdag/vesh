-- ============================================================================
-- TailorBird Production Database Indexing & Query Optimization Script
-- Target: Neon PostgreSQL (neondb)
-- Run in: Neon Console -> SQL Editor (as neondb_owner)
-- Description: Creates justified indexes to eliminate sequential scans, avoid
--              in-memory sorts, index foreign keys, and drop redundant duplicates.
-- ============================================================================

-- 8. OUTFIT CLOTHING ASSOCIATION
-- Supports reverse garment lookups: WHERE clothing_id = :cid
-- (Existing outfit_clothing_pkey only covers (outfit_id, clothing_id))
CREATE INDEX IF NOT EXISTS idx_outfit_clothing_clothing_id ON public.outfit_clothing (clothing_id, outfit_id);


-- 9. CLOTHING & WARDROBE
-- Supports user wardrobe sorting with zero in-memory sort: WHERE user_id = :uid ORDER BY created_at DESC
CREATE INDEX IF NOT EXISTS idx_clothing_user_created ON public.clothing (user_id, created_at DESC);

-- Supports category filtering on user wardrobe: WHERE user_id = :uid AND category = :cat
CREATE INDEX IF NOT EXISTS idx_clothing_user_category ON public.clothing (user_id, category);


-- 10. RECOMMENDATIONS
-- Supports active recommendation retrieval: WHERE user_id = :uid AND occasion = :occ AND created_at >= :cutoff
CREATE INDEX IF NOT EXISTS idx_recommendations_user_occasion_created ON public.recommendations (user_id, occasion, created_at DESC);

-- Supports foreign-key join from recommendations to outfits: WHERE outfit_id = :outfit_id
CREATE INDEX IF NOT EXISTS idx_recommendations_outfit_id ON public.recommendations (outfit_id);


-- 11. WEAR HISTORY
-- Supports recent wear history & repetition avoidance: WHERE user_id = :uid AND worn_at >= :cutoff ORDER BY worn_at DESC
CREATE INDEX IF NOT EXISTS idx_wear_history_user_worn ON public.wear_history (user_id, worn_at DESC);


-- 12. USERS (FUNCTIONAL / CASE-INSENSITIVE)
-- Supports case-insensitive login without full table scan: WHERE lower(email) = :email
CREATE INDEX IF NOT EXISTS idx_users_lower_email ON public.users (lower(email));

-- Supports case-insensitive profile lookups without full table scan: WHERE lower(username) = :username
CREATE INDEX IF NOT EXISTS idx_users_lower_username ON public.users (lower(username));


-- 13. DEDUPLICATION
-- Drop redundant index idx_learned_preferences_user (fully covered by unique index learned_preferences_user_id_key)
DROP INDEX IF EXISTS public.idx_learned_preferences_user;

-- ANALYZE tables to update PostgreSQL query planner statistics immediately
ANALYZE public.clothing;
ANALYZE public.clothing_analysis;
ANALYZE public.learned_preferences;
ANALYZE public.outfit_clothing;
ANALYZE public.outfits;
ANALYZE public.recommendation_feedback;
ANALYZE public.recommendations;
ANALYZE public.user_preferences;
ANALYZE public.users;
ANALYZE public.wear_history;
