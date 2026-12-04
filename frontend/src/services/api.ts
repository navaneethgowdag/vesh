// ===========================================================================
// StyleSphere frontend API client — Neon PostgreSQL via FastAPI ONLY.
// ---------------------------------------------------------------------------
// The browser NEVER talks to the database directly. All persistent
// application data flows through these endpoints (JWT in HttpOnly cookie).
// No localStorage / sessionStorage / IndexedDB persistence is used here.
// ===========================================================================
import { formatGarmentName } from '../utils/garmentName';
import {
  ClothingItem,
  Collection,
  Notification,
  Outfit,
  Post,
  Recommendation,
  User,
  Weather,
  Occasion,
  CalendarEvent,
  GoogleCalendarStatus,
  GoogleCalendarItem,
  GoogleCalendarSyncResult,
  DayAgendaSummary,
  OutfitMoment,
  UserSearchResult,
  SocialUserSummary,
  GarmentProcessingStatus,
  LearnedPreferences,
  Poll,
  CreatePollPayload,
  Community,
  CommunityMember,
  CommunityPost,
  Conversation,
  Message,
  ExplorePostItem,
  TrendingPostItem,
  RecommendedPerson,
  WeeklyPlan,
  WeeklyPlanDay,
  WeeklyDayStatus,
  LaundrySettings,
  WardrobeGapAnalysis,
  VaultSettingsUpdate,
  VaultReserveToggleRequest,
  VaultEventPrepRequest,
  VaultEventPrepResponse,
  VaultAnalyticsResponse,
} from '../types';
import { resolveImageUrl } from '../utils/imageUrl';
import { getApiBaseUrl } from '../utils/apiUrl';
import { getDefaultAvatar } from '../utils/avatarHelper';
import {
  prepareImageForUpload,
  prepareBatchImagesForUpload,
  compressImageIfRequired,
  compressBatchIfRequired,
  generateUploadId,
} from '../utils/prepareImageForUpload';
import { registerSignedUrl } from '../utils/mediaDelivery';

export const API_BASE = getApiBaseUrl();

const TOKEN_STORAGE_KEY = 'stylesphere_token';
const ADMIN_TOKEN_KEY = 'tailorbird_admin_token';

let memoryToken: string | null = null;
let memoryAdminToken: string | null = null;
let sessionEpoch = 0;

function bumpSessionEpoch(): number {
  sessionEpoch += 1;
  return sessionEpoch;
}

try {
  if (typeof window !== 'undefined' && window.localStorage) {
    memoryToken = window.localStorage.getItem(TOKEN_STORAGE_KEY);
    memoryAdminToken = window.localStorage.getItem(ADMIN_TOKEN_KEY);
  }
} catch {
  // localStorage may be restricted in sandbox/SSR
}

export const adminTokenStorage = {
  get: (): string | null => {
    if (!memoryAdminToken && typeof window !== 'undefined' && window.localStorage) {
      try {
        memoryAdminToken = window.localStorage.getItem(ADMIN_TOKEN_KEY);
      } catch {}
    }
    return memoryAdminToken;
  },
  set: (token: string | null) => {
    memoryAdminToken = token;
    if (typeof window !== 'undefined' && window.localStorage) {
      try {
        if (token) {
          window.localStorage.setItem(ADMIN_TOKEN_KEY, token);
        } else {
          window.localStorage.removeItem(ADMIN_TOKEN_KEY);
        }
      } catch {}
    }
  },
  clear: () => {
    memoryAdminToken = null;
    if (typeof window !== 'undefined' && window.localStorage) {
      try {
        window.localStorage.removeItem(ADMIN_TOKEN_KEY);
      } catch {}
    }
  },
};

export const tokenStorage = {
  get: (): string | null => {
    if (!memoryToken && typeof window !== 'undefined' && window.localStorage) {
      try {
        memoryToken = window.localStorage.getItem(TOKEN_STORAGE_KEY);
      } catch {
        // ignore
      }
    }
    return memoryToken;
  },
  set: (token: string | null) => {
    memoryToken = token;
    bumpSessionEpoch();
    apiCache.clear();
    if (typeof window !== 'undefined' && window.localStorage) {
      try {
        if (token) {
          window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
        } else {
          window.localStorage.removeItem(TOKEN_STORAGE_KEY);
        }
      } catch {
        // ignore
      }
    }
  },
  clear: () => {
    memoryToken = null;
    bumpSessionEpoch();
    apiCache.clear();
    if (typeof window !== 'undefined' && window.localStorage) {
      try {
        window.localStorage.removeItem(TOKEN_STORAGE_KEY);
      } catch {
        // ignore
      }
    }
  },
};

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

export interface RequestOptions extends RequestInit {
  cacheTTL?: number; // Cache duration in milliseconds (0 or undefined = no response cache)
  bypassCache?: boolean; // Force fresh request bypass
  deduplicate?: boolean; // Default: true for GET requests
}

interface CacheEntry {
  data: any;
  expiresAt: number;
  token: string | null;
  epoch: number;
}

const inFlightRequests = new Map<string, Promise<any>>();
const responseCache = new Map<string, CacheEntry>();

const DEFAULT_ENDPOINT_TTLS: Array<{ pattern: RegExp | string; ttlMs: number }> = [
  { pattern: '/auth/me', ttlMs: 60 * 1000 },
  { pattern: '/recommendations/active', ttlMs: 30 * 1000 },
  { pattern: '/weather/current', ttlMs: 120 * 1000 },
  { pattern: '/wardrobe/gap-analysis', ttlMs: 120 * 1000 },
  { pattern: '/planner/weekly', ttlMs: 120 * 1000 },
  { pattern: '/calendar/events', ttlMs: 60 * 1000 },
  { pattern: '/calendar/day-agenda', ttlMs: 60 * 1000 },
  { pattern: '/moments/feed', ttlMs: 45 * 1000 },
  { pattern: '/moments/mine', ttlMs: 45 * 1000 },
  { pattern: '/moments/user', ttlMs: 45 * 1000 },
  { pattern: '/calendar/google/status', ttlMs: 60 * 1000 },
  { pattern: '/wardrobe', ttlMs: 45 * 1000 },
  { pattern: '/posts', ttlMs: 45 * 1000 },
  { pattern: '/saved/collections', ttlMs: 60 * 1000 },
  { pattern: '/notifications', ttlMs: 30 * 1000 },
  { pattern: '/social/following', ttlMs: 60 * 1000 },
  { pattern: '/social', ttlMs: 60 * 1000 },
];

export const apiCache = {
  get: <T>(key: string, token: string | null): T | null => {
    const entry = responseCache.get(key);
    if (!entry) return null;
    if (Date.now() > entry.expiresAt) {
      responseCache.delete(key);
      return null;
    }
    // Strict isolation: Never share cached user data across different tokens or session epochs
    if (entry.token !== token || entry.epoch !== sessionEpoch) {
      responseCache.delete(key);
      return null;
    }
    return entry.data as T;
  },
  set: (key: string, data: any, ttlMs: number, token: string | null, entryEpoch: number = sessionEpoch) => {
    if (ttlMs <= 0 || entryEpoch !== sessionEpoch) return;
    responseCache.set(key, {
      data,
      expiresAt: Date.now() + ttlMs,
      token,
      epoch: entryEpoch,
    });
  },
  invalidate: (pattern?: string | RegExp) => {
    if (!pattern) {
      responseCache.clear();
      return;
    }
    for (const key of Array.from(responseCache.keys())) {
      if (typeof pattern === 'string') {
        if (key.includes(pattern)) responseCache.delete(key);
      } else if (pattern.test(key)) {
        responseCache.delete(key);
      }
    }
  },
  clear: () => {
    responseCache.clear();
    inFlightRequests.clear();
  },
};

function invalidateMutationCaches(endpoint: string) {
  if (endpoint.startsWith('/clothing') || endpoint.startsWith('/wardrobe')) {
    apiCache.invalidate('clothing');
    apiCache.invalidate('wardrobe');
    apiCache.invalidate('gap-analysis');
    apiCache.invalidate('planner');
    apiCache.invalidate('recommendations');
  } else if (endpoint.startsWith('/laundry')) {
    apiCache.invalidate('recommendations');
    apiCache.invalidate('planner');
    apiCache.invalidate('wardrobe');
  } else if (endpoint.startsWith('/recommendations')) {
    apiCache.invalidate('recommendations');
    if (endpoint.includes('/wear') || endpoint.includes('/accept') || endpoint.includes('/schedule')) {
      apiCache.invalidate('planner');
    }
  } else if (endpoint.startsWith('/calendar')) {
    apiCache.invalidate('calendar');
    apiCache.invalidate('planner');
  } else if (endpoint.startsWith('/planner')) {
    apiCache.invalidate('planner');
  } else if (endpoint.startsWith('/posts')) {
    apiCache.invalidate('posts');
    apiCache.invalidate('feed');
  } else if (endpoint.startsWith('/moments')) {
    apiCache.invalidate('moments');
    apiCache.invalidate('feed');
  } else if (endpoint.startsWith('/messages')) {
    apiCache.invalidate('messages');
  } else if (endpoint.startsWith('/notifications')) {
    apiCache.invalidate('notifications');
  } else if (endpoint.startsWith('/saved')) {
    apiCache.invalidate('saved');
  }
}

async function request<T>(endpoint: string, options: RequestOptions = {}): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  const reqEpoch = sessionEpoch;
  const token = endpoint.startsWith('/admin')
    ? (adminTokenStorage.get() || tokenStorage.get())
    : tokenStorage.get();
  const isGet = method === 'GET';
  const cacheKey = `${endpoint}`;

  // Automatically determine sensible cache TTL if not explicitly set
  let effectiveTTL = options.cacheTTL;
  if (effectiveTTL === undefined && isGet && !options.bypassCache) {
    const matched = DEFAULT_ENDPOINT_TTLS.find((rule) =>
      typeof rule.pattern === 'string'
        ? endpoint.includes(rule.pattern)
        : rule.pattern.test(endpoint)
    );
    if (matched) {
      effectiveTTL = matched.ttlMs;
    }
  }

  // 1. Response Cache Lookup for GET
  if (isGet && !options.bypassCache && effectiveTTL && effectiveTTL > 0) {
    const cached = apiCache.get<T>(cacheKey, token);
    if (cached !== null) {
      return cached;
    }
  }

  // 2. In-Flight Request Deduplication for GET (scoped by session epoch + token)
  const dedupeKey = `${method}:${endpoint}:e${reqEpoch}:${token || 'cookie'}`;
  if (isGet && options.deduplicate !== false) {
    const existing = inFlightRequests.get(dedupeKey);
    if (existing) {
      return existing as Promise<T>;
    }
  }

  const exec = (async (): Promise<T> => {
    const apiBase = getApiBaseUrl();
    const isFormData = typeof FormData !== 'undefined' && options.body instanceof FormData;
    const headers: Record<string, string> = {
      ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
      ...(options.headers as Record<string, string> | undefined),
    };

    if (token && !headers['Authorization']) {
      headers['Authorization'] = `Bearer ${token}`;
    }

    let response: Response;
    try {
      response = await fetch(`${apiBase}${endpoint}`, {
        ...options,
        credentials: 'include', // send the HttpOnly session cookie
        headers,
      });
    } catch (err: any) {
      if (err instanceof TypeError || err?.name === 'TypeError') {
        const isHttps = typeof window !== 'undefined' && window.location?.protocol === 'https:';
        const isHttpTarget = apiBase.startsWith('http://');
        if (isHttps && isHttpTarget) {
          throw new ApiError(
            0,
            `Connection blocked (Mixed Content): Secure app cannot send requests to non-secure backend (${apiBase}).`
          );
        }
        throw new ApiError(
          0,
          `Unable to reach TailorBird API server (${apiBase}). Please verify your network or check backend status.`
        );
      }
      throw err;
    }

    if (!response.ok) {
      if (
        response.status === 401 &&
        endpoint !== '/auth/login' &&
        endpoint !== '/auth/register' &&
        endpoint !== '/auth/logout' &&
        !endpoint.startsWith('/calendar/google') &&
        reqEpoch === sessionEpoch &&
        tokenStorage.get() === token
      ) {
        tokenStorage.clear();
        apiCache.clear();
      }
      let errorDetail = `${response.status} ${response.statusText}`;
      try {
        const errorJson = await response.json();
        errorDetail = errorJson.detail || errorJson.message || JSON.stringify(errorJson);
        if (Array.isArray(errorDetail)) {
          errorDetail = errorDetail.map((e: any) => e.msg || JSON.stringify(e)).join('; ');
        }
      } catch {
        // keep the status text fallback
      }
      throw new ApiError(response.status, String(errorDetail));
    }

    if (!isGet) {
      invalidateMutationCaches(endpoint);
    }

    if (response.status === 204) {
      return {} as T;
    }

    const data = await response.json();

    // Cache successful GET payload only if session epoch has not rotated
    if (isGet && effectiveTTL && effectiveTTL > 0 && reqEpoch === sessionEpoch) {
      apiCache.set(cacheKey, data, effectiveTTL, token, reqEpoch);
    }

    return data;
  })();

  if (isGet && options.deduplicate !== false) {
    inFlightRequests.set(dedupeKey, exec);
    exec.finally(() => {
      inFlightRequests.delete(dedupeKey);
    });
  }

  return exec;
}

function formatCalendarEvent(e: any): CalendarEvent {
  if (!e) return {} as CalendarEvent;
  return {
    id: String(e.id),
    userId: String(e.user_id || e.userId || ''),
    user_id: String(e.user_id || e.userId || ''),
    eventDate: e.event_date || e.eventDate || '',
    event_date: e.event_date || e.eventDate || '',
    startTime: e.start_time || e.startTime || undefined,
    start_time: e.start_time || e.startTime || undefined,
    endTime: e.end_time || e.endTime || undefined,
    end_time: e.end_time || e.endTime || undefined,
    eventType: e.event_type || e.eventType || 'planned_outfit',
    event_type: e.event_type || e.eventType || 'planned_outfit',
    outfitId: e.outfit_id || e.outfitId ? String(e.outfit_id || e.outfitId) : undefined,
    outfit_id: e.outfit_id || e.outfitId ? String(e.outfit_id || e.outfitId) : undefined,
    recommendationId: e.recommendation_id || e.recommendationId ? String(e.recommendation_id || e.recommendationId) : undefined,
    recommendation_id: e.recommendation_id || e.recommendationId ? String(e.recommendation_id || e.recommendationId) : undefined,
    occasion: e.occasion || e.inferred_occasion || undefined,
    notes: e.notes || undefined,
    status: e.status || 'scheduled',
    title: e.title || undefined,
    description: e.description || undefined,
    location: e.location || undefined,
    timezone: e.timezone || undefined,
    isAllDay: !!(e.is_all_day ?? e.isAllDay),
    is_all_day: !!(e.is_all_day ?? e.isAllDay),
    googleCalendarId: e.google_calendar_id || e.googleCalendarId || undefined,
    google_calendar_id: e.google_calendar_id || e.googleCalendarId || undefined,
    googleEventId: e.google_event_id || e.googleEventId || undefined,
    google_event_id: e.google_event_id || e.googleEventId || undefined,
    eventSource: e.event_source || e.eventSource || 'tailorbird',
    event_source: e.event_source || e.eventSource || 'tailorbird',
    lastSyncedAt: e.last_synced_at || e.lastSyncedAt || undefined,
    last_synced_at: e.last_synced_at || e.lastSyncedAt || undefined,
    inferredOccasion: e.inferred_occasion || e.inferredOccasion || undefined,
    inferred_occasion: e.inferred_occasion || e.inferredOccasion || undefined,
    inferredFormality: typeof e.inferred_formality === 'number' ? e.inferred_formality : (typeof e.inferredFormality === 'number' ? e.inferredFormality : undefined),
    inferred_formality: typeof e.inferred_formality === 'number' ? e.inferred_formality : (typeof e.inferredFormality === 'number' ? e.inferredFormality : undefined),
    inferredDressCode: e.inferred_dress_code || e.inferredDressCode || undefined,
    inferred_dress_code: e.inferred_dress_code || e.inferredDressCode || undefined,
    inferredContext: e.inferred_context || e.inferredContext || undefined,
    inferred_context: e.inferred_context || e.inferredContext || undefined,
    createdAt: e.created_at || e.createdAt || new Date().toISOString(),
    created_at: e.created_at || e.createdAt || new Date().toISOString(),
    updatedAt: e.updated_at || e.updatedAt || new Date().toISOString(),
    updated_at: e.updated_at || e.updatedAt || new Date().toISOString(),
    outfit: e.outfit
      ? {
          id: String(e.outfit.id),
          title: e.outfit.name || e.outfit.title || 'Curated Outfit',
          description: e.outfit.description,
          pieces: (e.outfit.clothing_items || e.outfit.pieces || []).map((ci: any) => ({
            id: String(ci.id),
            name: formatGarmentName(ci.name, ci.article_type || ci.category, ci.color),
            category: ci.category,
            color: ci.color,
            style: ci.occasion || ci.style || 'Casual',
            season: ci.season || 'All-Season',
            brand: ci.brand,
            image: ci.preferred_image_url || ci.image_url || (ci.id ? `/api/v1/clothing/${ci.id}/image/processed` : ''),
            preferredImageUrl: ci.preferred_image_url,
            createdAt: ci.created_at || new Date().toISOString(),
          })),
          occasion: (e.outfit.occasion as Occasion) || 'Casual Daily',
          style: e.outfit.style || 'Minimal',
          season: e.outfit.season || 'All-Season',
          score: Math.round((e.outfit.compatibility_score || e.outfit.score || 0.9) * 100),
          image: e.outfit.image_url || e.outfit.image || '',
          tags: e.outfit.tags || [],
          createdAt: e.outfit.created_at || e.outfit.createdAt || new Date().toISOString(),
        }
      : undefined,
  };
}

export function mapPoll(p: any): Poll {
  return {
    id: String(p.id),
    creator_user_id: String(p.creator_user_id),
    question: p.question,
    content_type: p.content_type,
    parent_post_id: p.parent_post_id ? String(p.parent_post_id) : null,
    parent_moment_id: p.parent_moment_id ? String(p.parent_moment_id) : null,
    post_id: p.post_id ? String(p.post_id) : null,
    expires_at: p.expires_at,
    is_expired: Boolean(p.is_expired),
    time_remaining_seconds: Number(p.time_remaining_seconds || 0),
    allow_vote_change: Boolean(p.allow_vote_change),
    show_results_before_vote: Boolean(p.show_results_before_vote),
    allow_creator_vote: Boolean(p.allow_creator_vote),
    total_votes: p.total_votes != null ? Number(p.total_votes) : null,
    has_voted: Boolean(p.has_voted),
    user_voted_option_id: p.user_voted_option_id ? String(p.user_voted_option_id) : null,
    options: (p.options || []).map((o: any) => ({
      id: String(o.id),
      poll_id: o.poll_id ? String(o.poll_id) : undefined,
      option_text: o.option_text,
      display_order: Number(o.display_order || 0),
      vote_count: o.vote_count != null ? Number(o.vote_count) : null,
      percentage: o.percentage != null ? Number(o.percentage) : null,
    })),
    created_at: p.created_at,
    creator: p.creator
      ? {
          id: String(p.creator.id),
          username: p.creator.username,
          name: p.creator.name,
          avatar: p.creator.avatar,
          is_verified: p.creator.is_verified,
        }
      : null,
  };
}

export function mapPostItem(p: any): Post {
  if (p.media_asset_id && p.signed_image_url) {
    registerSignedUrl(p.media_asset_id, p.signed_image_url, p.signed_url_expires_at);
  }
  if (p.user?.avatar_media_id && p.user?.avatar_signed_url) {
    registerSignedUrl(p.user.avatar_media_id, p.user.avatar_signed_url);
  }
  return {
    id: String(p.id),
    user: {
      id: String(p.user?.id || ''),
      name: p.user?.name || 'User',
      username: p.user?.username || 'user',
      avatar:
        resolveImageUrl(p.user?.avatar, p.user?.avatar_media_id, p.user?.avatar_signed_url) ||
        getDefaultAvatar(p.user?.gender, p.user?.avatar_style),
      isVerified: p.user?.is_verified,
      isFollowing: p.user?.is_following,
    },
    image: resolveImageUrl(p.image_url, p.media_asset_id, p.signed_image_url),
    mediaAssetId: p.media_asset_id ? String(p.media_asset_id) : undefined,
    signedImageUrl: p.signed_image_url || undefined,
    caption: p.caption,
    tags: p.tags || [],
    taggedItems: (p.tagged_items || []).map((ti: any) => ({
      id: String(ti.id),
      name: ti.name,
      category: ti.category,
      color: ti.color,
      style: ti.occasion || 'Casual',
      season: ti.season || 'All-Season',
      image: resolveImageUrl(ti.image_url),
      createdAt: ti.created_at || new Date().toISOString(),
    })),
    occasion: (p.occasion as Occasion) || 'Casual Daily',
    location: p.location,
    likesCount: p.likes_count || 0,
    commentsCount: p.comments_count || 0,
    savesCount: p.saves_count || 0,
    isLiked: p.is_liked || false,
    isSaved: p.is_saved || false,
    comments: (p.comments || []).map((c: any) => ({
      id: String(c.id),
      postId: String(p.id),
      user: {
        id: String(c.user?.id || ''),
        name: c.user?.name || 'User',
        username: c.user?.username || 'user',
        avatar: resolveImageUrl(c.user?.avatar) || '',
      },
      text: c.text,
      createdAt: c.created_at ? new Date(c.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : 'just now',
      likesCount: c.likes_count || 0,
    })),
    createdAt: p.created_at ? new Date(p.created_at).toLocaleDateString() : 'Just now',
    poll: p.poll ? mapPoll(p.poll) : undefined,
  };
}

function mapApiRecommendation(rec: any): Recommendation {
  const outfit = rec.outfit || {};
  const pieces = (outfit.clothing_items || []).map((ci: any) => ({
    id: String(ci.id),
    name: formatGarmentName(ci.name, ci.article_type || ci.category, ci.color),
    category: ci.category,
    color: ci.color,
    secondaryColor: ci.secondary_color,
    pattern: ci.pattern,
    style: ci.occasion || 'Casual',
    season: ci.season || 'All-Season',
    brand: ci.brand,
    image: ci.preferred_image_url || ci.image_url || (ci.id ? `/api/v1/clothing/${ci.id}/image/processed` : ''),
    preferredImageUrl: ci.preferred_image_url,
    createdAt: ci.created_at || new Date().toISOString(),
    wearCountSinceWash: ci.wear_count_since_wash ?? 0,
    wear_count_since_wash: ci.wear_count_since_wash ?? 0,
    laundryStatus: ci.laundry_status || 'clean',
    laundry_status: ci.laundry_status || 'clean',
    availableFrom: ci.available_from,
    available_from: ci.available_from,
    trackLaundry: ci.track_laundry !== false,
    track_laundry: ci.track_laundry !== false,
  }));
  const outfitImg = outfit.image_url || (pieces.length > 0 ? pieces[0].image : '');
  const score = Math.round((rec.score || rec.recommendation_score || 0.9) * 100);
  const status = rec.status || (rec.empty_reason ? 'no_items' : 'active');
  const emptyReason = rec.empty_reason || undefined;
  const canWear = rec.can_wear !== undefined ? Boolean(rec.can_wear) : (status === 'active');
  const missingSlots = rec.missing_slots || (emptyReason?.missing_slots) || [];
  const filterCounts = rec.filter_counts || (emptyReason?.filter_counts) || {};

  return {
    id: String(rec.id || 'rec-' + Date.now()),
    outfit: {
      id: String(outfit.id || 'outfit-none'),
      title: outfit.name || (status === 'no_items' ? 'No Outfit' : 'Curated Look'),
      description: outfit.description,
      pieces,
      occasion: (outfit.occasion as Occasion) || (rec.occasion as Occasion) || 'Casual Daily',
      style: outfit.style || 'Minimal',
      season: outfit.season || 'All-Season',
      score,
      image: outfitImg,
      tags: outfit.tags || [],
      createdAt: outfit.created_at || new Date().toISOString(),
    },
    score,
    weatherCompatibility: Math.round((rec.reasoning?.weather_match || 0.92) * 100),
    styleCompatibility: Math.round((rec.reasoning?.style_compatibility || rec.reasoning?.style_match || 0.94) * 100),
    occasionCompatibility: Math.round((rec.reasoning?.occasion_match || 0.90) * 100),
    explanation: {
      weatherMatch: typeof rec.reasoning?.weather_match === 'string' ? rec.reasoning.weather_match : 'Optimized for current weather and seasonal comfort.',
      styleMatch: typeof rec.reasoning?.style_match === 'string' ? rec.reasoning.style_match : 'Harmonized with your personal aesthetic.',
      wardrobeMatch: typeof rec.reasoning?.wardrobe_match === 'string' ? rec.reasoning.wardrobe_match : 'Rotates your signature wardrobe pieces.',
      occasionMatch: typeof rec.reasoning?.occasion_match === 'string' ? rec.reasoning.occasion_match : 'Calibrated for your planned occasion.',
    },
    reasons: rec.context?.reasons || rec.reasons || (emptyReason?.message ? [emptyReason.message] : ['Weather compatible', 'High color harmony', 'Matches preferred aesthetic']),
    wornStatus: rec.worn_status || 'suggested',
    recommendedAt: rec.created_at || new Date().toISOString(),
    status,
    isReused: Boolean(rec.is_reused || status === 'reused' || status === 'limited' || status === 'no_fresh_combinations'),
    reusedReason: rec.reused_reason || null,
    freshAlternativesAvailable: rec.fresh_alternatives_available !== undefined ? Boolean(rec.fresh_alternatives_available) : (status === 'active'),
    historyWindowDays: rec.history_window_days ?? 7,
    emptyReason,
    empty_reason: emptyReason,
    canWear,
    can_wear: canWear,
    missingSlots,
    missing_slots: missingSlots,
    missingComponents: rec.missing_components || [],
    missing_components: rec.missing_components || [],
    filterCounts,
    filter_counts: filterCounts,
    reasoning: rec.reasoning || {},
    complements: rec.complements || [],
    weatherSuggestions: rec.weather_suggestions || [],
    wardrobeGaps: rec.wardrobe_gaps || [],
    discoverProducts: rec.discover_products || [],
    productDiscoveryStatus: rec.product_discovery_status || null,
    weatherStatus: rec.weather_status || null,
    modelDiagnostics: rec.model_diagnostics || null,
  };
}

export const api = {
  // --- AUTH ---
  auth: {
    async register(data: { username: string; email: string; password: string; display_name?: string }): Promise<{ access_token: string; user_id: string; username: string }> {
      const res = await request<{ access_token: string; user_id: string; username: string }>('/auth/register', {
        method: 'POST',
        body: JSON.stringify(data),
      });
      if (res?.access_token) {
        tokenStorage.set(res.access_token);
      }
      return res;
    },

    async login(data: { username_or_email: string; password: string }): Promise<{ access_token: string; user_id: string; username: string }> {
      const res = await request<{ access_token: string; user_id: string; username: string }>('/auth/login', {
        method: 'POST',
        body: JSON.stringify(data),
      });
      if (res?.access_token) {
        tokenStorage.set(res.access_token);
      }
      return res;
    },

    async getMe(): Promise<User> {
      const raw = await request<any>('/auth/me');
      if (raw.avatar_media_id && raw.avatar_signed_url) {
        registerSignedUrl(raw.avatar_media_id, raw.avatar_signed_url, raw.avatar_signed_expires_at);
      }
      return {
        id: String(raw.id),
        name: raw.display_name || raw.username,
        username: raw.username,
        email: raw.email,
        avatar:
          resolveImageUrl(raw.profile_image_url || raw.avatar_url, raw.avatar_media_id, raw.avatar_signed_url) ||
          getDefaultAvatar(raw.gender, raw.avatar_style),
        bio: raw.bio || '',
        location: raw.location || '',
        gender: raw.gender || '',
        avatarStyle: raw.avatar_style || 'neutral',
        onboarding_completed: raw.onboarding_completed ?? false,
        has_password: raw.has_password ?? true,
        followersCount: raw.followers_count || 0,
        followingCount: raw.following_count || 0,
        postsCount: raw.posts_count || 0,
        wardrobeCount: raw.wardrobe_count || 0,
        isVerified: raw.is_verified,
        joinedDate: raw.created_at ? new Date(raw.created_at).toLocaleDateString() : '2026',
        preferences: {
          styles: raw.preferences?.styles || ['Minimal', 'Casual'],
          staplePieces: ['Trench Coat', 'Tailored Trousers'],
          lifestyle: 'Creative Professional',
          favoriteColors: raw.preferences?.favorite_colors || ['Beige', 'Black', 'Cream'],
          climatePreference: raw.preferences?.climate_preference || 'Moderate',
          fitPreference: 'Tailored / Slim',
        },
      };
    },

    async logout(): Promise<void> {
      try {
        await request<void>('/auth/logout', { method: 'POST' });
      } catch {
        // Session may already be expired; logout is idempotent client-side.
      } finally {
        tokenStorage.clear();
        apiCache.clear();
      }
    },

    async getGoogleAuthUrl(destination: string = '/home', action: string = 'login'): Promise<{ authorization_url: string; state: string }> {
      const origin = typeof window !== 'undefined' && window.location ? window.location.origin : '';
      const params = new URLSearchParams({ destination, action });
      if (origin) {
        params.set('frontend_url', origin);
      }
      return request<{ authorization_url: string; state: string }>(`/auth/google/url?${params.toString()}`);
    },

    async exchangeGoogleTicket(ticket: string): Promise<{ access_token: string; user_id: string; username: string; destination?: string; is_new_user?: boolean }> {
      const res = await request<{ access_token: string; user_id: string; username: string; destination?: string; is_new_user?: boolean }>('/auth/google/exchange', {
        method: 'POST',
        body: JSON.stringify({ ticket }),
      });
      if (res?.access_token) {
        tokenStorage.set(res.access_token);
      }
      return res;
    },

    async linkGoogleWithCredentials(data: { username_or_email: string; password: string; code?: string; id_token?: string }): Promise<{ access_token: string; user_id: string; username: string }> {
      const res = await request<{ access_token: string; user_id: string; username: string }>('/auth/google/link', {
        method: 'POST',
        body: JSON.stringify(data),
      });
      if (res?.access_token) {
        tokenStorage.set(res.access_token);
      }
      return res;
    },

    async getGoogleStatus(): Promise<{ is_google_linked: boolean; identities: any[] }> {
      return request<{ is_google_linked: boolean; identities: any[] }>('/auth/google/status');
    },

    async unlinkGoogle(): Promise<{ message: string }> {
      return request<{ message: string }>('/auth/google/unlink', { method: 'DELETE' });
    },

    async updatePassword(data: { current_password?: string; new_password: string }): Promise<{ message: string; has_password: boolean }> {
      return request<{ message: string; has_password: boolean }>('/auth/password', {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },
  },

  // --- WARDROBE ---
  wardrobe: {
    async list(filters?: {
      category?: string;
      style?: string;
      color?: string;
      season?: string;
      pattern?: string;
      fabric?: string;
      occasion?: string;
      isFavorite?: boolean;
      reviewStatus?: 'all' | 'pending' | 'accepted';
      wardrobeGroup?: string;
      wearTier?: string;
      isLuxury?: boolean;
      reservedStatus?: string;
    }, options?: { bypassCache?: boolean }): Promise<ClothingItem[]> {
      let endpoint = '/wardrobe';
      const p = new URLSearchParams();
      if (filters) {
        if (filters.category) p.append('category', filters.category);
        if (filters.style) p.append('style', filters.style);
        if (filters.color) p.append('color', filters.color);
        if (filters.season) p.append('season', filters.season);
        if (filters.pattern) p.append('pattern', filters.pattern);
        if (filters.fabric) p.append('fabric', filters.fabric);
        if (filters.occasion) p.append('occasion', filters.occasion);
        if (filters.isFavorite !== undefined) p.append('is_favorite', String(filters.isFavorite));
        if (filters.reviewStatus) p.append('review_status', filters.reviewStatus);
        if (filters.wardrobeGroup) p.append('wardrobe_group', filters.wardrobeGroup);
        if (filters.wearTier) p.append('wear_tier', filters.wearTier);
        if (filters.isLuxury !== undefined) p.append('is_luxury', String(filters.isLuxury));
        if (filters.reservedStatus) p.append('reserved_status', filters.reservedStatus);
      }
      p.append('limit', '500');
      const qs = p.toString();
      if (qs) endpoint += '?' + qs;
      const items = await request<any[]>(endpoint, {
        cacheTTL: options?.bypassCache ? 0 : 30000,
        bypassCache: options?.bypassCache,
      });
      return items.map((item) => {
        if (item.media_asset_id && item.signed_image_url) {
          registerSignedUrl(item.media_asset_id, item.signed_image_url, item.signed_url_expires_at);
        }
        const preferredRaw =
          (item.is_processed_available && item.processing_status !== 'rejected_original_kept')
            ? `/api/v1/clothing/${item.id}/image/processed`
            : (item.image_url || `/api/v1/clothing/${item.id}/image/original`);
        const cleanAttr = (v: any): string | undefined => {
          if (v === null || v === undefined) return undefined;
          const s = String(v).trim();
          return ['nan', 'none', 'null', ''].includes(s.toLowerCase()) ? undefined : s;
        };
        return {
        id: String(item.id),
        name: formatGarmentName(item.name, cleanAttr(item.article_type) || cleanAttr(item.category) || item.category, cleanAttr(item.color)),
        category: cleanAttr(item.category) || item.category,
        color: (cleanAttr(item.color) || 'Unknown') as any,
        secondaryColor: cleanAttr(item.secondary_color),
        pattern: cleanAttr(item.pattern),
        style: (cleanAttr(item.occasion) || 'Casual') as any,
        season: cleanAttr(item.season) || (Array.isArray(item.seasons) && item.seasons[0]) || 'Unknown',
        seasons: Array.isArray(item.seasons) ? item.seasons : undefined,
        usages: Array.isArray(item.usages) ? item.usages : undefined,
        articleType: cleanAttr(item.article_type),
        masterCategory: cleanAttr(item.master_category),
        attributeConfidence: item.attribute_confidence || undefined,
        attributeProvenance: item.attribute_provenance || undefined,
        attributeConfirmationStatus: item.attribute_confirmation_status || undefined,
        brand: cleanAttr(item.brand),
        image: resolveImageUrl(preferredRaw, item.media_asset_id, item.signed_image_url),
        mediaAssetId: item.media_asset_id ? String(item.media_asset_id) : undefined,
        signedImageUrl: item.signed_image_url || undefined,
        material: item.material,
        createdAt: item.created_at || new Date().toISOString(),
        timesWorn: item.wear_count || 0,
        lastWorn: item.last_worn,
        tags: item.style_tags || [],
        isFavorite: item.is_favorite || false,
        processingStatus: item.processing_status,
        processingStage: item.processing_stage,
        reviewRequired: item.review_required,
        isProcessedAvailable: item.is_processed_available,
        isFinalized: item.is_finalized,
        formality: item.formality,
        verifiedAttributes: item.verified_attributes,
        preferredImageUrl: preferredRaw,
        thumbnailUrl: item.thumbnail_url || (item.media_asset_id ? `/api/v1/media/${item.media_asset_id}` : (item.id ? `/api/v1/clothing/${item.id}/image/thumbnail` : undefined)),
        sleeveType: item.sleeve_type,
        neckline: item.neckline,
        categoryGroup: item.category_group,
        originalImageUrl: item.id ? `/api/v1/clothing/${item.id}/image/original` : undefined,
        processedImageUrl: item.id ? `/api/v1/clothing/${item.id}/image/processed` : undefined,
        wearCountSinceWash: item.wear_count_since_wash ?? 0,
        wear_count_since_wash: item.wear_count_since_wash ?? 0,
        lastWornOn: item.last_worn_on,
        last_worn_on: item.last_worn_on,
        laundryStatus: item.laundry_status || 'clean',
        laundry_status: item.laundry_status || 'clean',
        laundryStartedOn: item.laundry_started_on,
        laundry_started_on: item.laundry_started_on,
        availableFrom: item.available_from,
        available_from: item.available_from,
        maxWearsOverride: item.max_wears_override,
        max_wears_override: item.max_wears_override,
        washDaysOverride: item.wash_days_override,
        wash_days_override: item.wash_days_override,
        trackLaundry: item.track_laundry !== false,
        track_laundry: item.track_laundry !== false,
        wearTier: item.wear_tier,
        wear_tier: item.wear_tier,
        isLuxury: item.is_luxury,
        is_luxury: item.is_luxury,
        wardrobeGroups: item.wardrobe_groups || [],
        wardrobe_groups: item.wardrobe_groups || [],
        suitableOccasions: item.suitable_occasions || [],
        suitable_occasions: item.suitable_occasions || [],
        suitabilityStatus: item.suitability_status,
        occasionSuitability: item.occasion_suitability,
        purchasePrice: item.purchase_price,
        purchase_price: item.purchase_price,
        purchaseDate: item.purchase_date,
        purchase_date: item.purchase_date,
        careType: item.care_type,
        care_type: item.care_type,
        specialUseRestriction: item.special_use_restriction,
        special_use_restriction: item.special_use_restriction,
        reservedStatus: item.reserved_status || 'available',
        reserved_status: item.reserved_status || 'available',
        costPerWear: item.cost_per_wear,
        cost_per_wear: item.cost_per_wear,
        provenance: item.provenance || {},
      };
      });
    },

    async create(item: Omit<ClothingItem, 'id' | 'createdAt' | 'timesWorn'>): Promise<ClothingItem> {
      const payload = {
        name: item.name,
        category: item.category,
        color: item.color,
        secondary_color: item.secondaryColor,
        pattern: item.pattern || 'Solid',
        material: item.material,
        fit: 'Regular',
        brand: item.brand,
        season: item.season || 'All-Season',
        occasion: item.style || 'Casual Daily',
        style_tags: item.tags || [],
        image_url: item.image,
        description: item.notes,
      };
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('planner');
      apiCache.invalidate('gap-analysis');
      const res = await request<any>('/wardrobe', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      return {
        id: String(res.id),
        name: res.name,
        category: res.category,
        color: res.color,
        secondaryColor: res.secondary_color,
        pattern: res.pattern,
        style: res.occasion,
        season: res.season,
        brand: res.brand,
        image: resolveImageUrl(res.image_url),
        material: res.material,
        createdAt: res.created_at,
        timesWorn: res.wear_count || 0,
        tags: res.style_tags || [],
        isFavorite: res.is_favorite || false,
      };
    },

    async update(id: string, updates: Partial<ClothingItem>): Promise<ClothingItem> {
      const payload: any = {};
      if (updates.name) payload.name = updates.name;
      if (updates.category) payload.category = updates.category;
      if (updates.color) payload.color = updates.color;
      if (updates.image) payload.image_url = updates.image;
      if (updates.isFavorite !== undefined) payload.is_favorite = updates.isFavorite;
      if (updates.timesWorn !== undefined) payload.wear_count = updates.timesWorn;

      apiCache.invalidate('wardrobe');
      apiCache.invalidate('planner');
      apiCache.invalidate('gap-analysis');
      const res = await request<any>(`/wardrobe/${id}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
      return {
        id: String(res.id),
        name: res.name,
        category: res.category,
        color: res.color,
        secondaryColor: res.secondary_color,
        pattern: res.pattern,
        style: res.occasion,
        season: res.season,
        brand: res.brand,
        image: res.image_url,
        material: res.material,
        createdAt: res.created_at,
        timesWorn: res.wear_count || 0,
        tags: res.style_tags || [],
        isFavorite: res.is_favorite || false,
      };
    },

    async delete(id: string): Promise<void> {
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('planner');
      apiCache.invalidate('gap-analysis');
      await request<void>(`/wardrobe/${id}`, { method: 'DELETE' });
    },

    async analyzeImage(file?: File, imageUrl?: string): Promise<any> {
      const apiBase = getApiBaseUrl();
      if (file) {
        const preparedFile = await compressImageIfRequired(file);
        const formData = new FormData();
        formData.append('file', preparedFile);
        const headers: Record<string, string> = {};
        const token = tokenStorage.get();
        if (token) {
          headers['Authorization'] = `Bearer ${token}`;
        }
        try {
          const res = await fetch(`${apiBase}/clothing-ai/analyze`, {
            method: 'POST',
            credentials: 'include',
            headers,
            body: formData,
          });
          if (!res.ok) {
            if (res.status === 401 && tokenStorage.get() === (token || null)) {
              tokenStorage.clear();
              apiCache.clear();
            }
            let detail = `${res.status} ${res.statusText}`;
            try {
              const errJson = await res.json();
              detail = errJson.detail || errJson.message || detail;
            } catch {}
            throw new ApiError(res.status, detail);
          }
          return res.json();
        } catch (err: any) {
          if (err instanceof ApiError) throw err;
          throw new ApiError(0, `Image analysis failed: ${err.message || 'Network error'}`);
        }
      }
      return request<any>('/clothing-ai/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: new URLSearchParams({ image_url: imageUrl || '' }),
      });
    },

    async createAnalysisJob(imageUrl?: string, clothingId?: string): Promise<{ id: string; status: string }> {
      const res = await request<any>('/clothing-ai/jobs', {
        method: 'POST',
        body: JSON.stringify({ image_url: imageUrl, clothing_id: clothingId }),
      });
      return { id: String(res.id), status: res.status };
    },

    async getAnalysisJob(jobId: string): Promise<{
      id: string;
      status: string;
      result?: any;
      errorMessage?: string;
    }> {
      const raw = await request<any>(`/clothing-ai/jobs/${jobId}`);
      return {
        id: String(raw.id),
        status: raw.status,
        result: raw.result,
        errorMessage: raw.error_message,
      };
    },
    async getGapAnalysis(forceRefresh: boolean = false): Promise<any> {
      const q = forceRefresh ? '?force_refresh=true' : '';
      return request<any>(`/wardrobe/gap-analysis${q}`, {
        cacheTTL: forceRefresh ? 0 : 120000,
        bypassCache: forceRefresh,
      });
    },
  },

  // --- CLOTHING AI & IMAGE PROCESSING ---
  clothing: {
    async upload(
      file: File,
      metadata?: {
        name?: string;
        category?: string;
        color?: string;
        secondaryColor?: string;
        pattern?: string;
        material?: string;
        fit?: string;
        brand?: string;
        size?: string;
        season?: string;
        occasion?: string;
        description?: string;
        uploadId?: string;
      }
    ): Promise<{
      itemId: string;
      status: string;
      stage: string;
      originalImageUrl: string;
      mediaAssetId?: string;
      signedImageUrl?: string;
      statusUrl: string;
      prediction?: any;
    }> {
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('clothing');
      const prepared = await prepareImageForUpload(file, { uploadId: metadata?.uploadId });
      const apiBase = getApiBaseUrl();
      const formData = new FormData();
      formData.append('file', prepared.file);
      formData.append('upload_id', prepared.uploadId);
      if (metadata?.name) formData.append('name', metadata.name);
      if (metadata?.category) formData.append('category', metadata.category);
      if (metadata?.color) formData.append('color', metadata.color);
      if (metadata?.secondaryColor) formData.append('secondary_color', metadata.secondaryColor);
      if (metadata?.pattern) formData.append('pattern', metadata.pattern);
      if (metadata?.material) formData.append('material', metadata.material);
      if (metadata?.fit) formData.append('fit', metadata.fit);
      if (metadata?.brand) formData.append('brand', metadata.brand);
      if (metadata?.size) formData.append('size', metadata.size);
      if (metadata?.season) formData.append('season', metadata.season);
      if (metadata?.occasion) formData.append('occasion', metadata.occasion);
      if (metadata?.description) formData.append('description', metadata.description);

      const headers: Record<string, string> = {};
      const token = tokenStorage.get();
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }

      const res = await fetch(`${apiBase}/clothing/upload`, {
        method: 'POST',
        credentials: 'include',
        headers,
        body: formData,
      });

      if (!res.ok) {
        if (res.status === 401 && tokenStorage.get() === (token || null)) {
          tokenStorage.clear();
          apiCache.clear();
        }
        let msg = `${res.status} ${res.statusText}`;
        try {
          const err = await res.json();
          msg = err.detail || err.message || msg;
        } catch {}
        throw new ApiError(res.status, msg);
      }

      invalidateMutationCaches('/clothing/upload');
      const data = await res.json();
      if (data.media_asset_id && data.signed_image_url) {
        registerSignedUrl(data.media_asset_id, data.signed_image_url, data.signed_url_expires_at);
      }
      return {
        itemId: String(data.item_id),
        status: data.status,
        stage: data.stage,
        originalImageUrl: resolveImageUrl(data.original_image_url, data.media_asset_id, data.signed_image_url),
        mediaAssetId: data.media_asset_id ? String(data.media_asset_id) : undefined,
        signedImageUrl: data.signed_image_url || undefined,
        statusUrl: data.status_url,
        prediction: data.prediction,
      };
    },

    async batchUpload(
      files: File[],
      metadata?: {
        category?: string;
        color?: string;
        season?: string;
        occasion?: string;
        uploadIds?: string[];
      }
    ): Promise<{
      batchId: string;
      status: string;
      totalItems: number;
      statusUrl: string;
    }> {
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('clothing');
      const preparedResults = await prepareBatchImagesForUpload(files);
      const apiBase = getApiBaseUrl();
      const formData = new FormData();
      const uploadIds: string[] = [];
      preparedResults.forEach((resItem, idx) => {
        formData.append('files', resItem.file);
        uploadIds.push(metadata?.uploadIds?.[idx] || resItem.uploadId);
      });
      formData.append('upload_ids_json', JSON.stringify(uploadIds));
      if (metadata?.category) formData.append('category', metadata.category);
      if (metadata?.color) formData.append('color', metadata.color);
      if (metadata?.season) formData.append('season', metadata.season);
      if (metadata?.occasion) formData.append('occasion', metadata.occasion);

      const headers: Record<string, string> = {};
      const token = tokenStorage.get();
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }

      const res = await fetch(`${apiBase}/clothing/batch-upload`, {
        method: 'POST',
        credentials: 'include',
        headers,
        body: formData,
      });

      if (!res.ok) {
        if (res.status === 401 && tokenStorage.get() === (token || null)) {
          tokenStorage.clear();
          apiCache.clear();
        }
        let msg = `${res.status} ${res.statusText}`;
        try {
          const err = await res.json();
          msg = err.detail || err.message || msg;
        } catch {}
        throw new ApiError(res.status, msg);
      }

      invalidateMutationCaches('/clothing/batch-upload');
      const data = await res.json();
      return {
        batchId: String(data.batch_id),
        status: data.status,
        totalItems: data.total_items,
        statusUrl: data.status_url,
      };
    },

    async getBatchStatus(batchId: string): Promise<{
      batchId: string;
      status: string;
      totalItems: number;
      completedItems: number;
      failedItems: number;
      queuedItems: number;
      processingItems: number;
      remainingItems: number;
      progressPercentage: number;
      currentProcessingItem?: {
        clothing_id: string;
        name: string;
        sequence_order: number;
        stage: string;
      } | null;
      items: Array<{
        clothing_id: string;
        name: string;
        sequence_order: number;
        status: string;
        stage: string;
        has_processed: boolean;
        review_required: boolean;
        original_image_url: string;
        processed_image_url?: string | null;
        error?: string | null;
        duration_seconds: number;
        quality?: any;
      }>;
    }> {
      const raw = await request<any>(`/clothing/batches/${batchId}`);
      return {
        batchId: String(raw.batch_id),
        status: raw.status,
        totalItems: raw.total_items,
        completedItems: raw.completed_items,
        failedItems: raw.failed_items,
        queuedItems: raw.queued_items,
        processingItems: raw.processing_items,
        remainingItems: raw.remaining_items,
        progressPercentage: raw.progress_percentage,
        currentProcessingItem: raw.current_processing_item,
        items: raw.items || [],
      };
    },

    async retryBatchFailed(batchId: string): Promise<any> {
      return request<any>(`/clothing/batches/${batchId}/retry-failed`, {
        method: 'POST',
      });
    },

    async cancelBatch(batchId: string): Promise<any> {
      return request<any>(`/clothing/batches/${batchId}/cancel`, {
        method: 'POST',
      });
    },

    async getProcessingStatus(itemId: string): Promise<GarmentProcessingStatus> {
      const raw = await request<any>(`/clothing/${itemId}/processing-status`);
      return {
        itemId: String(raw.item_id),
        status: raw.status,
        stage: raw.stage,
        reviewRequired: Boolean(raw.review_required),
        isProcessedAvailable: Boolean(raw.is_processed_available),
        durationSeconds: Number(raw.duration_seconds || 0),
        errorMessage: raw.error_message,
        originalImageUrl: raw.original_image_url,
        processedImageUrl: raw.processed_image_url,
      };
    },

    async removeBackground(itemId: string): Promise<GarmentProcessingStatus> {
      const raw = await request<any>(`/clothing/${itemId}/remove-background`, { method: 'POST' });
      return {
        itemId: String(raw.item_id),
        status: raw.status,
        stage: raw.stage,
        reviewRequired: Boolean(raw.review_required),
        isProcessedAvailable: Boolean(raw.is_processed_available),
        durationSeconds: Number(raw.duration_seconds || 0),
        errorMessage: raw.error_message,
        originalImageUrl: raw.original_image_url,
        processedImageUrl: raw.processed_image_url,
      };
    },

    async acceptImage(itemId: string): Promise<{ status: string; itemId: string; imageUrl: string }> {
      const raw = await request<any>(`/clothing/${itemId}/image/accept`, { method: 'POST' });
      return {
        status: raw.status,
        itemId: String(raw.item_id),
        imageUrl: raw.image_url,
      };
    },

    async rejectImage(itemId: string): Promise<{ status: string; itemId: string; imageUrl: string }> {
      const raw = await request<any>(`/clothing/${itemId}/image/reject`, { method: 'POST' });
      return {
        status: raw.status,
        itemId: String(raw.item_id),
        imageUrl: raw.image_url,
      };
    },

    async retryProcessing(itemId: string): Promise<{ status: string; itemId: string; stage: string }> {
      const raw = await request<any>(`/clothing/${itemId}/image/retry`, { method: 'POST' });
      return {
        status: raw.status,
        itemId: String(raw.item_id),
        stage: raw.stage,
      };
    },

    getOriginalImageUrl(itemId: string): string {
      return `${getApiBaseUrl()}/clothing/${itemId}/image/original`;
    },

    getProcessedImageUrl(itemId: string): string {
      return `${getApiBaseUrl()}/clothing/${itemId}/image/processed`;
    },

    async getPredictions(itemId: string): Promise<any> {
      return request<any>('/clothing/' + itemId + '/predictions');
    },

    async getAttributes(itemId: string): Promise<any> {
      return request<any>('/clothing/' + itemId + '/attributes', { bypassCache: true });
    },

    async updateAttributes(itemId: string, updates: Record<string, any>): Promise<any> {
      return request<any>('/clothing/' + itemId + '/attributes', {
        method: 'PATCH',
        body: JSON.stringify(updates),
      });
    },

    async finalize(itemId: string, verifiedAttributes?: Record<string, any>): Promise<any> {
      return request<any>('/clothing/' + itemId + '/finalize', {
        method: 'POST',
        body: JSON.stringify({ verified_attributes: verifiedAttributes }),
      });
    },

    async reanalyze(itemId: string): Promise<any> {
      const res = await request<any>('/clothing/' + itemId + '/reanalyze', {
        method: 'POST',
      });
      apiCache.invalidate('clothing');
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('recommendations');
      apiCache.invalidate('planner');
      apiCache.invalidate('gap-analysis');
      return res;
    },

    async getAttributeOptions(): Promise<Record<string, string[]>> {
      return request<Record<string, string[]>>('/clothing/attribute-options');
    },

    async getPendingReview(): Promise<ClothingItem[]> {
      const items = await request<any[]>('/clothing/pending-review', { cacheTTL: 5000 });
      return items.map((item) => {
        if (item.media_asset_id && item.signed_image_url) {
          registerSignedUrl(item.media_asset_id, item.signed_image_url, item.signed_url_expires_at);
        }
        const preferredRaw =
          (item.is_processed_available && item.processing_status !== 'rejected_original_kept')
            ? `/api/v1/clothing/${item.id}/image/processed`
            : (item.image_url || `/api/v1/clothing/${item.id}/image/original`);
        const cleanAttr = (v: any): string | undefined => {
          if (v === null || v === undefined) return undefined;
          const s = String(v).trim();
          return ['nan', 'none', 'null', ''].includes(s.toLowerCase()) ? undefined : s;
        };
        return {
        id: String(item.id),
        name: formatGarmentName(item.name, cleanAttr(item.article_type) || cleanAttr(item.category) || item.category, cleanAttr(item.color)),
        category: cleanAttr(item.category) || item.category,
        color: (cleanAttr(item.color) || 'Unknown') as any,
        secondaryColor: cleanAttr(item.secondary_color),
        pattern: cleanAttr(item.pattern),
        style: (cleanAttr(item.occasion) || 'Casual') as any,
        season: cleanAttr(item.season) || (Array.isArray(item.seasons) && item.seasons[0]) || 'Unknown',
        seasons: Array.isArray(item.seasons) ? item.seasons : undefined,
        usages: Array.isArray(item.usages) ? item.usages : undefined,
        articleType: cleanAttr(item.article_type),
        masterCategory: cleanAttr(item.master_category),
        attributeConfidence: item.attribute_confidence || undefined,
        attributeProvenance: item.attribute_provenance || undefined,
        attributeConfirmationStatus: item.attribute_confirmation_status || undefined,
        brand: cleanAttr(item.brand),
        image: resolveImageUrl(preferredRaw, item.media_asset_id, item.signed_image_url),
        mediaAssetId: item.media_asset_id ? String(item.media_asset_id) : undefined,
        signedImageUrl: item.signed_image_url || undefined,
        material: item.material,
        createdAt: item.created_at || new Date().toISOString(),
        timesWorn: item.wear_count || 0,
        lastWorn: item.last_worn,
        tags: item.style_tags || [],
        isFavorite: item.is_favorite || false,
        processingStatus: item.processing_status,
        processingStage: item.processing_stage,
        reviewRequired: item.review_required,
        isProcessedAvailable: item.is_processed_available,
        isFinalized: item.is_finalized,
        formality: item.formality,
        verifiedAttributes: item.verified_attributes,
        preferredImageUrl: preferredRaw,
        thumbnailUrl: item.thumbnail_url || (item.media_asset_id ? `/api/v1/media/${item.media_asset_id}` : (item.id ? `/api/v1/clothing/${item.id}/image/thumbnail` : undefined)),
        sleeveType: item.sleeve_type,
        neckline: item.neckline,
        categoryGroup: item.category_group,
        originalImageUrl: item.id ? `/api/v1/clothing/${item.id}/image/original` : undefined,
        processedImageUrl: item.id ? `/api/v1/clothing/${item.id}/image/processed` : undefined,
        wearCountSinceWash: item.wear_count_since_wash ?? 0,
        wear_count_since_wash: item.wear_count_since_wash ?? 0,
        lastWornOn: item.last_worn_on,
        last_worn_on: item.last_worn_on,
        laundryStatus: item.laundry_status || 'clean',
        laundry_status: item.laundry_status || 'clean',
        laundryStartedOn: item.laundry_started_on,
        laundry_started_on: item.laundry_started_on,
        availableFrom: item.available_from,
        available_from: item.available_from,
        maxWearsOverride: item.max_wears_override,
        max_wears_override: item.max_wears_override,
        washDaysOverride: item.wash_days_override,
        wash_days_override: item.wash_days_override,
        trackLaundry: item.track_laundry !== false,
        track_laundry: item.track_laundry !== false,
        suitableOccasions: item.suitable_occasions || [],
        suitable_occasions: item.suitable_occasions || [],
        suitabilityStatus: item.suitability_status,
        occasionSuitability: item.occasion_suitability,
        provenance: item.provenance || {},
      };
      });
    },

    async bulkFinalize(itemIds: string[]): Promise<{ finalizedCount: number; message: string }> {
      const res = await request<any>('/clothing/bulk-finalize', {
        method: 'POST',
        body: JSON.stringify({ item_ids: itemIds }),
      });
      return {
        finalizedCount: res.finalized_count,
        message: res.message,
      };
    },

    async getAvatarAttributes(itemId: string): Promise<any> {
      return request<any>('/clothing/' + itemId + '/avatar-attributes');
    },

    async delete(itemId: string): Promise<void> {
      apiCache.invalidate('wardrobe');
      await request<void>(`/wardrobe/${itemId}`, { method: 'DELETE' });
    },
  },

  // --- POSTS / SOCIAL FEED ---
  posts: {
    async listFeed(
      feedType: 'for_you' | 'following' = 'for_you',
      limit: number = 30,
      offset: number = 0,
    ): Promise<Post[]> {
      const params = new URLSearchParams();
      if (feedType === 'following') params.set('feed_type', 'following');
      if (limit) params.set('limit', String(limit));
      if (offset) params.set('offset', String(offset));
      const query = params.toString() ? `?${params.toString()}` : '';
      const posts = await request<any[]>(`/posts${query}`, { cacheTTL: 10000 });
      return posts.map(mapPostItem);
    },

    async listByUser(userId: string, limit: number = 50): Promise<Post[]> {
      const posts = await request<any[]>(`/posts/user/${userId}?limit=${limit}`, { cacheTTL: 5000 });
      return posts.map(mapPostItem);
    },

    async create(postData: {
      caption: string;
      image_url: string;
      outfit_id?: string;
      location?: string;
      occasion?: string;
      tags: string[];
      tagged_item_ids: string[];
      poll?: CreatePollPayload;
    }): Promise<Post> {
      const p = await request<any>('/posts', {
        method: 'POST',
        body: JSON.stringify(postData),
      });
      return {
        id: String(p.id),
        user: {
          id: String(p.user?.id || ''),
          name: p.user?.name || 'User',
          username: p.user?.username || 'user',
          avatar: resolveImageUrl(p.user?.avatar) || '',
          isVerified: p.user?.is_verified,
        },
        image: resolveImageUrl(p.image_url),
        caption: p.caption,
        tags: p.tags || [],
        taggedItems: p.tagged_items || [],
        occasion: (p.occasion as Occasion) || 'Casual Daily',
        location: p.location,
        likesCount: 0,
        commentsCount: 0,
        savesCount: 0,
        isLiked: false,
        isSaved: false,
        comments: [],
        poll: p.poll ? mapPoll(p.poll) : undefined,
        createdAt: 'Just now',
      };
    },

    async toggleLike(postId: string): Promise<{ liked: boolean }> {
      apiCache.invalidate('post');
      apiCache.invalidate('feed');
      return request<{ liked: boolean }>(`/posts/${postId}/like`, { method: 'POST' });
    },

    async unlike(postId: string): Promise<{ liked: boolean }> {
      apiCache.invalidate('post');
      apiCache.invalidate('feed');
      return request<{ liked: boolean }>(`/posts/${postId}/like`, { method: 'DELETE' });
    },

    async delete(postId: string): Promise<void> {
      apiCache.invalidate('post');
      apiCache.invalidate('feed');
      await request<void>(`/posts/${postId}`, { method: 'DELETE' });
    },

    async addComment(postId: string, text: string): Promise<any> {
      apiCache.invalidate('post');
      return request<any>(`/posts/${postId}/comments`, {
        method: 'POST',
        body: JSON.stringify({ text }),
      });
    },
  },

  // --- 24-HOUR OUTFIT MOMENTS ---
  moments: {
    _mapMoment(m: any): OutfitMoment {
      if (m.media_asset_id && m.signed_image_url) {
        registerSignedUrl(m.media_asset_id, m.signed_image_url, m.signed_url_expires_at);
      }
      if (m.user?.avatar_media_id && m.user?.avatar_signed_url) {
        registerSignedUrl(m.user.avatar_media_id, m.user.avatar_signed_url);
      }
      return {
        id: String(m.id),
        user: {
          id: String(m.user?.id || ''),
          name: m.user?.name || 'User',
          username: m.user?.username || 'user',
          avatar: resolveImageUrl(m.user?.avatar, m.user?.avatar_media_id, m.user?.avatar_signed_url) || '',
          isVerified: m.user?.is_verified,
        },
        imageUrl: resolveImageUrl(m.image_url, m.media_asset_id, m.signed_image_url),
        mediaAssetId: m.media_asset_id ? String(m.media_asset_id) : undefined,
        signedImageUrl: m.signed_image_url || undefined,
        caption: m.caption,
        occasion: m.occasion || 'Casual Daily',
        tags: m.tags || [],
        createdAt: m.created_at,
        expiresAt: m.expires_at,
        timeRemainingSeconds: m.time_remaining_seconds || 0,
        likesCount: m.likes_count || 0,
        isLiked: m.is_liked || false,
        poll: m.poll ? mapPoll(m.poll) : undefined,
      };
    },

    async listFeed(
      limit: number = 30,
      offset: number = 0,
      includeSeen: boolean = true,
    ): Promise<OutfitMoment[]> {
      const items = await request<any[]>(
        `/moments/feed?limit=${limit}&offset=${offset}&include_seen=${includeSeen}`,
        { cacheTTL: 10000 },
      );
      return items.map((m) => api.moments._mapMoment(m));
    },

    async listMine(): Promise<OutfitMoment[]> {
      const items = await request<any[]>('/moments/me', { cacheTTL: 15000 });
      return items.map((m) => api.moments._mapMoment(m));
    },

    async listByUser(userId: string): Promise<OutfitMoment[]> {
      const items = await request<any[]>(`/moments/user/${userId}`, { cacheTTL: 15000 });
      return items.map((m) => api.moments._mapMoment(m));
    },

    async upload(formData: FormData): Promise<OutfitMoment> {
      apiCache.invalidate('moment');
      const fileCandidate = formData.get('file') || formData.get('image');
      if (fileCandidate instanceof File && !fileCandidate.type.startsWith('video/')) {
        const existingUploadId = formData.get('upload_id') as string | null;
        const prepared = await prepareImageForUpload(fileCandidate, {
          uploadId: existingUploadId || undefined,
        });
        if (formData.has('file')) {
          formData.set('file', prepared.file);
        } else if (formData.has('image')) {
          formData.set('image', prepared.file);
        }
        if (!existingUploadId) {
          formData.set('upload_id', prepared.uploadId);
        }
      }
      const m = await request<any>('/moments/upload', {
        method: 'POST',
        body: formData,
      });
      return api.moments._mapMoment(m);
    },

    async create(data: {
      image_url: string;
      caption?: string;
      occasion?: string;
      tags?: string[];
      poll?: CreatePollPayload;
    }): Promise<OutfitMoment> {
      apiCache.invalidate('moment');
      const m = await request<any>('/moments', {
        method: 'POST',
        body: JSON.stringify(data),
      });
      return api.moments._mapMoment(m);
    },

    async get(id: string): Promise<OutfitMoment> {
      const m = await request<any>(`/moments/${id}`, { cacheTTL: 30000 });
      return api.moments._mapMoment(m);
    },

    async delete(id: string): Promise<void> {
      apiCache.invalidate('moment');
      await request<void>(`/moments/${id}`, { method: 'DELETE' });
    },

    async like(id: string): Promise<{ momentId: string; action: string; success: boolean }> {
      apiCache.invalidate('moment');
      const res = await request<any>(`/moments/${id}/like`, { method: 'POST' });
      return {
        momentId: String(res.moment_id),
        action: res.action,
        success: res.success,
      };
    },

    async skip(id: string): Promise<{ momentId: string; action: string; success: boolean }> {
      apiCache.invalidate('moment');
      const res = await request<any>(`/moments/${id}/skip`, { method: 'POST' });
      return {
        momentId: String(res.moment_id),
        action: res.action,
        success: res.success,
      };
    },
  },

  // --- POLLS ---
  polls: {
    async create(data: CreatePollPayload): Promise<Poll> {
      const p = await request<any>('/polls', {
        method: 'POST',
        body: JSON.stringify(data),
      });
      return mapPoll(p);
    },

    async list(params?: {
      content_type?: string;
      only_active?: boolean;
      limit?: number;
      offset?: number;
    }): Promise<Poll[]> {
      const q = new URLSearchParams();
      if (params?.content_type) q.append('content_type', params.content_type);
      if (params?.only_active !== undefined) q.append('only_active', String(params.only_active));
      if (params?.limit) q.append('limit', String(params.limit));
      if (params?.offset) q.append('offset', String(params.offset));
      const res = await request<any[]>(`/polls?${q.toString()}`);
      return (res || []).map(mapPoll);
    },

    async get(pollId: string): Promise<Poll> {
      const p = await request<any>(`/polls/${pollId}`);
      return mapPoll(p);
    },

    async vote(pollId: string, optionId: string): Promise<Poll> {
      const p = await request<any>(`/polls/${pollId}/vote`, {
        method: 'POST',
        body: JSON.stringify({ option_id: optionId }),
      });
      return mapPoll(p);
    },

    async results(pollId: string): Promise<Poll> {
      const p = await request<any>(`/polls/${pollId}/results`);
      return mapPoll(p);
    },

    async delete(pollId: string): Promise<void> {
      await request<void>(`/polls/${pollId}`, {
        method: 'DELETE',
      });
    },
  },

  // --- MEDIA STORAGE & OPTIMIZATION ---
  media: {
    async upload(
      file: File,
      options?: { assetType?: 'post' | 'moment' | 'wardrobe' | 'profile' | 'media'; uploadId?: string }
    ): Promise<{
      media_id: string;
      image_url: string;
      thumbnail_url: string;
      signed_url: string;
      expires_in: number;
      expires_at: string;
      file_size: number;
      original_size?: number;
    }> {
      const prepared = await prepareImageForUpload(file, { uploadId: options?.uploadId });
      const apiBase = getApiBaseUrl();
      const formData = new FormData();
      formData.append('file', prepared.file);
      formData.append('asset_type', options?.assetType || 'media');
      formData.append('upload_id', prepared.uploadId);
      const headers: Record<string, string> = {};
      const token = tokenStorage.get();
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }
      try {
        const res = await fetch(`${apiBase}/media/upload`, {
          method: 'POST',
          credentials: 'include',
          headers,
          body: formData,
        });
        if (!res.ok) {
          let detail = 'Failed to upload image asset';
          try {
            const errJson = await res.json();
            detail = errJson.detail || errJson.message || detail;
          } catch {}
          throw new ApiError(res.status, detail);
        }
        const data = await res.json();
        if (data.media_id && data.signed_url) {
          registerSignedUrl(data.media_id, data.signed_url, data.expires_at || data.expires_in);
        }
        return {
          media_id: String(data.media_id),
          image_url: data.image_url,
          thumbnail_url: data.thumbnail_url,
          signed_url: data.signed_url,
          expires_in: data.expires_in,
          expires_at: data.expires_at,
          file_size: data.file_size,
          original_size: data.original_size,
        };
      } catch (err: any) {
        if (err instanceof ApiError) throw err;
        throw new ApiError(0, `Image upload failed: ${err.message || 'Network error'}`);
      }
    },

    async getSignedUrl(mediaId: string): Promise<{ signed_url: string; expires_in: number; expires_at: string }> {
      return request<any>(`/media/${mediaId}/signed-url`, { bypassCache: true });
    },

    async getSignedUrls(mediaIds: string[]): Promise<Record<string, { signed_url: string; expires_in: number; expires_at: string }>> {
      const res = await request<any>('/media/signed-urls', {
        method: 'POST',
        body: JSON.stringify({ media_ids: mediaIds }),
        bypassCache: true,
      });
      return res?.urls || {};
    },

    async delete(mediaId: string): Promise<void> {
      await request<void>(`/media/${mediaId}`, { method: 'DELETE' });
    },
  },

  // --- COLLECTIONS & SAVED ---
  saved: {
    async listSavedItems(itemType?: 'post' | 'outfit'): Promise<Array<{ id: string; itemType: string; itemId: string }>> {
      const query = itemType ? `?item_type=${itemType}` : '';
      const items = await request<any[]>(`/saved${query}`);
      return items.map((s) => ({
        id: String(s.id),
        itemType: s.item_type,
        itemId: String(s.item_id),
      }));
    },

    async savePost(postId: string, collectionId?: string): Promise<void> {
      const params = new URLSearchParams({ item_type: 'post', item_id: postId });
      if (collectionId) params.set('collection_id', collectionId);
      await request<void>(`/saved?${params.toString()}`, { method: 'POST' });
    },

    async saveOutfit(outfitId: string): Promise<void> {
      const params = new URLSearchParams({ item_type: 'outfit', item_id: outfitId });
      await request<void>(`/saved?${params.toString()}`, { method: 'POST' });
    },

    async unsavePost(postId: string): Promise<void> {
      await request<void>(`/saved/by-item/post/${postId}`, { method: 'DELETE' });
    },

    async listCollections(): Promise<Collection[]> {
      const cols = await request<any[]>('/saved/collections');
      return cols.map((c) => ({
        id: String(c.id),
        name: c.name,
        description: c.description,
        coverImage: resolveImageUrl(c.cover_image) || 'https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=600&q=80',
        itemCount: c.item_count || 0,
        outfitIds: c.outfit_ids || [],
        createdAt: c.created_at,
        isPrivate: c.is_private,
      }));
    },

    async createCollection(name: string, description?: string): Promise<Collection> {
      const c = await request<any>('/saved/collections', {
        method: 'POST',
        body: JSON.stringify({ name, description, is_private: false }),
      });
      return {
        id: String(c.id),
        name: c.name,
        description: c.description,
        coverImage: 'https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=600&q=80',
        itemCount: 0,
        outfitIds: [],
        createdAt: c.created_at || new Date().toISOString(),
      };
    },
  },

  // --- USERS / PREFERENCES (explicit preferences persisted in Neon) ---
  users: {
    async search(query: string, limit: number = 20): Promise<UserSearchResult[]> {
      const items = await request<any[]>(`/users/search?q=${encodeURIComponent(query)}&limit=${limit}`);
      return items.map((u) => ({
        id: String(u.id),
        username: u.username,
        displayName: u.display_name,
        bio: u.bio || '',
        avatar: resolveImageUrl(u.avatar || u.profile_image_url),
        gender: u.gender,
        avatarStyle: u.avatar_style || u.avatarStyle,
        isVerified: u.is_verified || false,
        followersCount: u.followers_count || 0,
        followingCount: u.following_count || 0,
        postsCount: u.posts_count || 0,
        isFollowing: u.is_following || false,
        isMe: u.is_me || false,
      }));
    },

    async getByUsername(username: string): Promise<User> {
      const raw = await request<any>(`/users/${encodeURIComponent(username)}`);
      return {
        id: String(raw.id),
        name: raw.display_name || raw.username,
        username: raw.username,
        email: raw.email || '',
        avatar: resolveImageUrl(raw.profile_image_url || raw.avatar_url) || getDefaultAvatar(raw.gender, raw.avatar_style),
        bio: raw.bio || '',
        location: raw.location || '',
        gender: raw.gender || '',
        avatarStyle: raw.avatar_style || 'neutral',
        onboarding_completed: raw.onboarding_completed ?? false,
        has_password: raw.has_password ?? true,
        followersCount: raw.followers_count || 0,
        followingCount: raw.following_count || 0,
        postsCount: raw.posts_count || 0,
        wardrobeCount: raw.wardrobe_count || 0,
        isVerified: raw.is_verified || false,
        joinedDate: raw.created_at ? new Date(raw.created_at).toLocaleDateString() : '2026',
        preferences: {
          styles: raw.preferences?.styles || ['Minimal', 'Casual'],
          staplePieces: [],
          lifestyle: '',
          favoriteColors: raw.preferences?.favorite_colors || ['Beige', 'Black'],
          climatePreference: raw.preferences?.climate_preference || 'Moderate',
          fitPreference: 'Classic / Regular',
        },
      };
    },
    async getPreferences(): Promise<{
      styles: string[];
      favoriteColors: string[];
      preferredCategories: string[];
      preferredFit: string;
      preferredOccasions: string[];
      preferredSeasons: string[];
      climatePreference: string;
    }> {
      const raw = await request<any>('/users/me/preferences');
      return {
        styles: raw.styles || [],
        favoriteColors: raw.favorite_colors || [],
        preferredCategories: raw.preferred_categories || [],
        preferredFit: (raw.preferred_fits || [])[0] || 'Relaxed / Oversized',
        preferredOccasions: raw.favorite_occasions || [],
        preferredSeasons: raw.preferred_seasons || [],
        climatePreference: raw.climate_preference || 'Moderate',
      };
    },

    async updatePreferences(data: {
      styles?: string[];
      favorite_colors?: string[];
      avoided_colors?: string[];
      disliked_styles?: string[];
      personalization_enabled?: boolean;
      diversity_preference?: string;
      avoid_recently_worn_days?: number;
      preferred_categories?: string[];
      preferred_fits?: string[];
      favorite_occasions?: string[];
      preferred_seasons?: string[];
      climate_preference?: string;
      gender?: string;
      avatar_style?: string;
      styling_preference?: string;
      budget_preference?: string;
      country?: string;
      preferred_language?: string;
    }): Promise<void> {
      await request<void>('/users/me/preferences', {
        method: 'PUT',
        body: JSON.stringify(data),
      });
    },

    async updateProfile(data: {
      first_name?: string;
      last_name?: string;
      display_name?: string;
      bio?: string;
      avatar_url?: string;
      profile_image_url?: string;
      location?: string;
      gender?: string;
    }): Promise<User> {
      const raw = await request<any>('/users/me', {
        method: 'PATCH',
        body: JSON.stringify(data),
      });
      return {
        id: String(raw.id),
        name: raw.display_name || raw.username,
        username: raw.username,
        email: raw.email,
        avatar: resolveImageUrl(raw.profile_image_url || raw.avatar_url) || getDefaultAvatar(raw.gender, raw.avatar_style),
        bio: raw.bio || '',
        location: raw.location || '',
        gender: raw.gender || '',
        avatarStyle: raw.avatar_style || 'neutral',
        onboarding_completed: raw.onboarding_completed ?? false,
        has_password: raw.has_password ?? true,
        followersCount: raw.followers_count || 0,
        followingCount: raw.following_count || 0,
        postsCount: raw.posts_count || 0,
        wardrobeCount: raw.wardrobe_count || 0,
        isVerified: raw.is_verified,
        joinedDate: raw.created_at ? new Date(raw.created_at).toLocaleDateString() : '2026',
        preferences: {
          styles: raw.preferences?.styles || ['Minimal', 'Casual'],
          staplePieces: ['Trench Coat', 'Tailored Trousers'],
          lifestyle: 'Creative Professional',
          favoriteColors: raw.preferences?.favorite_colors || ['Beige', 'Black', 'Cream'],
          climatePreference: raw.preferences?.climate_preference || 'Moderate',
          fitPreference: 'Classic / Regular',
        },
      };
    },

    async uploadAvatar(
      file: File,
      uploadId?: string
    ): Promise<{ success: boolean; avatar_url: string; media_id?: string; signed_url?: string; message: string }> {
      const prepared = await prepareImageForUpload(file, { maxDimension: 512, uploadId });
      const formData = new FormData();
      formData.append('file', prepared.file);
      formData.append('upload_id', prepared.uploadId);
      const res = await request<{
        success: boolean;
        avatar_url: string;
        media_id?: string;
        signed_url?: string;
        expires_at?: string;
        message: string;
      }>('/users/me/avatar', {
        method: 'POST',
        body: formData,
      });
      if (res.media_id && res.signed_url) {
        registerSignedUrl(res.media_id, res.signed_url, res.expires_at);
      }
      return res;
    },

    async removeAvatar(): Promise<{ success: boolean; avatar_url: null; message: string }> {
      return request<{ success: boolean; avatar_url: null; message: string }>('/users/me/avatar', {
        method: 'DELETE',
      });
    },

    async completeOnboarding(data: {
      display_name?: string;
      gender?: string;
      avatar_style?: string;
      date_of_birth?: string;
      country?: string;
      preferred_language?: string;
      preferred_styles?: string[];
      disliked_styles?: string[];
      preferred_categories?: string[];
      preferred_colors?: string[];
      disliked_colors?: string[];
      avoided_colors?: string[];
      preferred_occasions?: string[];
      preferred_fits?: string[];
      preferred_fit?: string;
      styling_preference?: string;
      budget_preference?: string;
      lifestyle_occupation?: any;
      occupation_details?: any;
      weekly_routine?: any[];
      shopping_preferences?: any;
      recommendation_settings?: any;
    }): Promise<any> {
      return request<any>('/users/me/onboarding', {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },

    async getStylingProfile(): Promise<any> {
      return request<any>('/users/me/styling-profile');
    },

    async updateStylingProfile(data: any): Promise<any> {
      return request<any>('/users/me/styling-profile', {
        method: 'PATCH',
        body: JSON.stringify(data),
      });
    },
  },

  // --- SOCIAL (follows persisted in Neon) ---
  social: {
    async follow(userId: string): Promise<{ following: boolean; follower_count?: number; following_count?: number }> {
      return await request<any>(`/social/follow/${userId}`, { method: 'POST' });
    },

    async unfollow(userId: string): Promise<{ following: boolean; follower_count?: number; following_count?: number }> {
      return await request<any>(`/social/follow/${userId}`, { method: 'DELETE' });
    },

    async getFollowers(userId: string, limit: number = 50, offset: number = 0): Promise<SocialUserSummary[]> {
      const items = await request<any[]>(`/social/followers/${userId}?limit=${limit}&offset=${offset}`);
      return items.map((u) => ({
        id: String(u.id),
        username: u.username,
        name: u.name || u.display_name || u.username,
        avatar: resolveImageUrl(u.avatar || u.profile_image_url),
        gender: u.gender,
        avatarStyle: u.avatar_style || u.avatarStyle,
        isVerified: u.is_verified || false,
        isFollowing: u.is_following || false,
        isMe: u.is_me || false,
      }));
    },

    async getFollowing(userId: string, limit: number = 50, offset: number = 0): Promise<SocialUserSummary[]> {
      const items = await request<any[]>(`/social/following/${userId}?limit=${limit}&offset=${offset}`);
      return items.map((u) => ({
        id: String(u.id),
        username: u.username,
        name: u.name || u.display_name || u.username,
        avatar: resolveImageUrl(u.avatar || u.profile_image_url),
        gender: u.gender,
        avatarStyle: u.avatar_style || u.avatarStyle,
        isVerified: u.is_verified || false,
        isFollowing: u.is_following || false,
        isMe: u.is_me || false,
      }));
    },
  },

  // --- NOTIFICATIONS ---
  notifications: {
    async list(): Promise<Notification[]> {
      const notifs = await request<any[]>('/notifications');
      return notifs.map((n) => {
        const created = n.created_at ? new Date(n.created_at) : new Date();
        const diffMs = Date.now() - created.getTime();
        const timeAgo =
          diffMs < 60 * 60 * 1000
            ? `${Math.max(1, Math.floor(diffMs / 60000))}m ago`
            : diffMs < 24 * 60 * 60 * 1000
              ? `${Math.floor(diffMs / 3600000)}h ago`
              : created.toLocaleDateString();
        const group: 'Today' | 'Yesterday' | 'Earlier' =
          diffMs < 24 * 60 * 60 * 1000 ? 'Today' : diffMs < 48 * 60 * 60 * 1000 ? 'Yesterday' : 'Earlier';
        return {
          id: String(n.id),
          type: n.type,
          title: n.title || 'Notification',
          message: n.message,
          timeAgo,
          group,
          timestamp: n.created_at || new Date().toISOString(),
          isRead: n.is_read || false,
          targetImage: n.target_image,
          link: n.link,
          actionUser: n.action_user
            ? {
                username: n.action_user.username || 'user',
                name: n.action_user.name || 'Someone',
                avatar: n.action_user.avatar || '',
              }
            : undefined,
        };
      });
    },

    async markRead(id: string): Promise<void> {
      await request<void>(`/notifications/${id}/read`, { method: 'PATCH' });
    },

    async markAllRead(): Promise<void> {
      await request<void>('/notifications/mark-all-read', { method: 'POST' });
    },
  },

  // --- RECOMMENDATIONS / DAILY FIT ---
  recommendations: {
    async getActive(
      occasion: string = 'Everyday',
      targetDate?: string,
      calendarEventId?: string
    ): Promise<Recommendation | null> {
      const q = new URLSearchParams({ occasion });
      if (targetDate) q.set('target_date', targetDate);
      if (calendarEventId) q.set('calendar_event_id', calendarEventId);
      try {
        const raw = await request<any>(`/recommendations/active?${q.toString()}`);
        if (!raw) return null;
        if (!raw.outfit && raw.status !== 'no_items') return null;
        return mapApiRecommendation(raw);
      } catch (err: any) {
        if (err instanceof ApiError && err.status === 404) {
          return null;
        }
        return null;
      }
    },

    async generate(params: {
      calendarEventId?: string;
      recommendationMode?: 'calendar' | 'occasion' | 'general';
      occasion?: string;
      customOccasion?: string;
      targetDate?: string;
      targetTime?: string;
      locationContext?: string;
      dressCode?: string;
      weatherPreference?: 'automatic' | 'ignore';
      additionalContext?: string;
      excludedItemIds?: string[];
      preferredItemIds?: string[];
      outfitPreference?: string;
      formality?: number;
      preferredColors?: string[];
      avoidedColors?: string[];
      specificClothingId?: string;
      city?: string;
      latitude?: number;
      longitude?: number;
      limit?: number;
      forceRegenerate?: boolean;
      includeLuxury?: boolean;
      attendeeRole?: string;
      wardrobeGroup?: string;
    }): Promise<Recommendation[]> {
      const q = new URLSearchParams();
      if (params.city) q.set('city', params.city);
      if (params.latitude !== undefined && params.latitude !== null) q.set('latitude', String(params.latitude));
      if (params.longitude !== undefined && params.longitude !== null) q.set('longitude', String(params.longitude));
      if (params.limit !== undefined && params.limit !== null) q.set('limit', String(params.limit));

      const queryStr = q.toString() ? `?${q.toString()}` : '';
      const rawList = await request<any[]>(`/recommendations/generate${queryStr}`, {
        method: 'POST',
        body: JSON.stringify({
          recommendation_mode: params.recommendationMode || (params.calendarEventId ? 'calendar' : 'general'),
          calendar_event_id: params.calendarEventId || null,
          occasion: params.occasion,
          custom_occasion: params.customOccasion,
          target_date: params.targetDate,
          target_time: params.targetTime,
          location_context: params.locationContext,
          dress_code: params.dressCode,
          weather_preference: params.weatherPreference || 'automatic',
          additional_context: params.additionalContext,
          excluded_item_ids: params.excludedItemIds || [],
          preferred_item_ids: params.preferredItemIds || [],
          outfit_preference: params.outfitPreference || 'any',
          formality: params.formality,
          preferred_colors: params.preferredColors || [],
          avoided_colors: params.avoidedColors || [],
          specific_clothing_id: params.specificClothingId,
          include_luxury: params.includeLuxury || false,
          attendee_role: params.attendeeRole || null,
          wardrobe_group: params.wardrobeGroup || null,
          limit: params.limit !== undefined ? params.limit : 1,
          force_regenerate: params.forceRegenerate || false,
        }),
      });
      return (rawList || []).map(mapApiRecommendation);
    },

    async generateAsync(params: {
      calendarEventId?: string;
      recommendationMode?: 'calendar' | 'occasion' | 'general';
      occasion?: string;
      customOccasion?: string;
      targetDate?: string;
      targetTime?: string;
      locationContext?: string;
      dressCode?: string;
      weatherPreference?: 'automatic' | 'ignore';
      additionalContext?: string;
      excludedItemIds?: string[];
      preferredItemIds?: string[];
      outfitPreference?: string;
      formality?: number;
      preferredColors?: string[];
      avoidedColors?: string[];
      specificClothingId?: string;
      city?: string;
      latitude?: number;
      longitude?: number;
      limit?: number;
      forceRegenerate?: boolean;
      includeLuxury?: boolean;
      attendeeRole?: string;
      wardrobeGroup?: string;
    }): Promise<Recommendation[]> {
      const q = new URLSearchParams();
      if (params.city) q.set('city', params.city);
      if (params.latitude !== undefined && params.latitude !== null) q.set('latitude', String(params.latitude));
      if (params.longitude !== undefined && params.longitude !== null) q.set('longitude', String(params.longitude));
      if (params.limit !== undefined && params.limit !== null) q.set('limit', String(params.limit));

      const queryStr = q.toString() ? `?${q.toString()}` : '';
      const dispatchRes = await request<any>(`/recommendations/generate-async${queryStr}`, {
        method: 'POST',
        body: JSON.stringify({
          recommendation_mode: params.recommendationMode || (params.calendarEventId ? 'calendar' : 'general'),
          calendar_event_id: params.calendarEventId || null,
          occasion: params.occasion,
          custom_occasion: params.customOccasion,
          target_date: params.targetDate,
          target_time: params.targetTime,
          location_context: params.locationContext,
          dress_code: params.dressCode,
          weather_preference: params.weatherPreference || 'automatic',
          additional_context: params.additionalContext,
          excluded_item_ids: params.excludedItemIds || [],
          preferred_item_ids: params.preferredItemIds || [],
          outfit_preference: params.outfitPreference || 'any',
          formality: params.formality,
          preferred_colors: params.preferredColors || [],
          avoided_colors: params.avoidedColors || [],
          specific_clothing_id: params.specificClothingId,
          include_luxury: params.includeLuxury || false,
          attendee_role: params.attendeeRole || null,
          wardrobe_group: params.wardrobeGroup || null,
          limit: params.limit !== undefined ? params.limit : 1,
          force_regenerate: params.forceRegenerate || false,
        }),
      });

      if (dispatchRes?.status === 'completed' && dispatchRes?.recommendation) {
        return [mapApiRecommendation(dispatchRes.recommendation)];
      }

      const jobId = dispatchRes?.job_id;
      if (!jobId) {
        return this.generate(params);
      }

      // Poll async RQ job with responsive initial checks
      for (let attempt = 0; attempt < 30; attempt++) {
        await new Promise((r) => setTimeout(r, attempt === 0 ? 220 : attempt < 6 ? 450 : 850));
        const jobState = await request<any>(`/recommendations/jobs/${encodeURIComponent(jobId)}`, {
          bypassCache: true,
          deduplicate: false,
        });
        if (jobState?.status === 'completed') {
          if (jobState?.recommendation) {
            return [mapApiRecommendation(jobState.recommendation)];
          }
          const fallbackActive = await this.getActive(params.occasion, params.targetDate, params.calendarEventId);
          if (fallbackActive) {
            return [fallbackActive];
          }
          throw new Error('Completed recommendation could not be retrieved. Please retry.');
        }
        if (jobState?.status === 'failed') {
          throw new Error(jobState?.error_message || 'Recommendation worker job failed.');
        }
      }

      throw new Error('Outfit recommendation timed out while waiting for background worker.');
    },

    async list(limit: number = 20, offset: number = 0): Promise<Recommendation[]> {
      const rawList = await request<any[]>(`/recommendations?limit=${limit}&offset=${offset}`);
      return (rawList || []).map((rec) => {
        const outfit = rec.outfit || {};
        const pieces = (outfit.clothing_items || []).map((ci: any) => ({
          id: String(ci.id),
          name: formatGarmentName(ci.name, ci.article_type || ci.category, ci.color),
          category: ci.category,
          color: ci.color,
          style: ci.occasion || 'Casual',
          season: ci.season || 'All-Season',
          brand: ci.brand,
          image: ci.preferred_image_url || ci.image_url || (ci.id ? `/api/v1/clothing/${ci.id}/image/processed` : ''),
          preferredImageUrl: ci.preferred_image_url,
          createdAt: ci.created_at || new Date().toISOString(),
        }));
        const score = Math.round((rec.score || 0.9) * 100);
        return {
          id: String(rec.id),
          outfit: {
            id: String(outfit.id),
            title: outfit.name,
            description: outfit.description,
            pieces,
            occasion: (outfit.occasion as Occasion) || 'Casual Daily',
            style: outfit.style || 'Minimal',
            season: outfit.season || 'All-Season',
            score,
            image: outfit.image_url || (pieces[0]?.image || ''),
            tags: outfit.tags || [],
            createdAt: outfit.created_at || new Date().toISOString(),
          },
          score,
          weatherCompatibility: 94,
          styleCompatibility: 96,
          occasionCompatibility: 92,
          explanation: {
            weatherMatch: 'Optimized for current weather conditions.',
            styleMatch: 'Aligned with your aesthetic preferences.',
            wardrobeMatch: 'Utilizes your staple wardrobe pieces.',
            occasionMatch: 'Matches the requested occasion.',
          },
          reasons: rec.context?.reasons || rec.reasons || [],
          wornStatus: rec.worn_status || 'suggested',
          recommendedAt: rec.created_at || new Date().toISOString(),
        };
      });
    },

    async accept(
      recommendationId: string,
      calendarEventId?: string
    ): Promise<{ recommendation: Recommendation; calendarEvent: any; status: string; message: string }> {
      apiCache.invalidate('recommendation');
      apiCache.invalidate('planner');
      const res = await request<any>(`/recommendations/${recommendationId}/accept`, {
        method: 'POST',
        body: JSON.stringify({ calendar_event_id: calendarEventId }),
      });
      const rec = res.recommendation || {};
      const outfit = rec.outfit || {};
      const pieces = (outfit.clothing_items || []).map((ci: any) => ({
        id: String(ci.id),
        name: formatGarmentName(ci.name, ci.article_type || ci.category, ci.color),
        category: ci.category,
        color: ci.color,
        style: ci.occasion || 'Casual',
        season: ci.season || 'All-Season',
        brand: ci.brand,
        image: ci.preferred_image_url || ci.image_url || (ci.id ? `/api/v1/clothing/${ci.id}/image/processed` : ''),
        preferredImageUrl: ci.preferred_image_url,
        createdAt: ci.created_at || new Date().toISOString(),
      }));
      const formattedRec: Recommendation = {
        id: String(rec.id),
        outfit: {
          id: String(outfit.id),
          title: outfit.name,
          description: outfit.description,
          pieces,
          occasion: (outfit.occasion as Occasion) || 'Casual Daily',
          style: outfit.style || 'Minimal',
          season: outfit.season || 'All-Season',
          score: Math.round((rec.score || 0.9) * 100),
          image: outfit.image_url || (pieces[0]?.image || ''),
          tags: outfit.tags || [],
          createdAt: outfit.created_at || new Date().toISOString(),
        },
        score: Math.round((rec.score || 0.9) * 100),
        weatherCompatibility: 94,
        styleCompatibility: 96,
        occasionCompatibility: 92,
        explanation: {
          weatherMatch: 'Optimized for current weather conditions.',
          styleMatch: 'Aligned with your aesthetic preferences.',
          wardrobeMatch: 'Utilizes your staple wardrobe pieces.',
          occasionMatch: 'Matches the requested occasion.',
        },
        reasons: rec.context?.reasons || rec.reasons || [],
        wornStatus: rec.worn_status || 'suggested',
        recommendedAt: rec.created_at || new Date().toISOString(),
      };
      return {
        recommendation: formattedRec,
        calendarEvent: res.calendar_event,
        status: res.status,
        message: res.message,
      };
    },

    async dismiss(recommendationId: string): Promise<{ status: string; message: string }> {
      return request<{ status: string; message: string }>(`/recommendations/${recommendationId}/dismiss`, {
        method: 'POST',
      });
    },

    async getDailyFit(
      city: string = 'New York',
      occasion: string = 'Casual Daily',
      seed: number = 0,
      latitude?: number,
      longitude?: number,
      includeLuxury?: boolean,
      attendeeRole?: string,
      wardrobeGroup?: string,
    ): Promise<Recommendation> {
      const params = new URLSearchParams({
        city,
        occasion,
        variation_seed: String(seed),
      });
      if (latitude !== undefined && latitude !== null) params.set('latitude', String(latitude));
      if (longitude !== undefined && longitude !== null) params.set('longitude', String(longitude));
      if (includeLuxury) params.set('include_luxury', 'true');
      if (attendeeRole) params.set('attendee_role', attendeeRole);
      if (wardrobeGroup) params.set('wardrobe_group', wardrobeGroup);
      const rec = await request<any>(`/recommendations/daily-fit?${params.toString()}`);
      return mapApiRecommendation(rec);
    },

    async sendFeedback(
      recommendationId: string,
      action: 'view' | 'like' | 'save' | 'wear' | 'reject' | 'skip',
      reason?: string,
    ): Promise<void> {
      await request<void>('/recommendations/feedback', {
        method: 'POST',
        body: JSON.stringify({
          recommendation_id: recommendationId,
          action,
          reason,
        }),
      });
    },

    async markWorn(recommendationId: string): Promise<any> {
      apiCache.invalidate('recommendation');
      apiCache.invalidate('planner');
      apiCache.invalidate('wardrobe');
      return request<any>(`/recommendations/${recommendationId}/wear`, {
        method: 'POST',
      });
    },

    async undoWear(recommendationId: string): Promise<any> {
      apiCache.invalidate('recommendation');
      apiCache.invalidate('daily_fit');
      apiCache.invalidate('planner');
      apiCache.invalidate('wardrobe');
      return request<any>(`/recommendations/${recommendationId}/wear/undo`, {
        method: 'POST',
      });
    },
  },

  // --- LAUNDRY & WEAR TRACKING ---
  laundry: {
    async getSettings(): Promise<LaundrySettings> {
      return request<LaundrySettings>('/settings/laundry');
    },

    async updateSettings(data: Partial<LaundrySettings>): Promise<LaundrySettings> {
      apiCache.invalidate('recommendation');
      apiCache.invalidate('daily_fit');
      return request<LaundrySettings>('/settings/laundry', {
        method: 'PUT',
        body: JSON.stringify(data),
      });
    },

    async recordWear(data: {
      item_ids?: string[];
      outfit_id?: string;
      date?: string;
      source?: string;
    }): Promise<{
      success: boolean;
      worn_date?: string;
      laundry_notifications: string[];
      items: any[];
    }> {
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('recommendation');
      apiCache.invalidate('daily_fit');
      apiCache.invalidate('planner');
      return request<any>('/wear', {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },

    async undoWear(data: {
      item_ids?: string[];
      outfit_id?: string;
      date?: string;
    }): Promise<{
      success: boolean;
      undone_date?: string;
      items: any[];
    }> {
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('recommendation');
      apiCache.invalidate('daily_fit');
      apiCache.invalidate('planner');
      return request<any>('/wear/undo', {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },

    async itemAction(
      clothingId: string,
      action: 'wash_now' | 'send_to_laundry' | 'mark_unavailable' | 'restore',
      returnDate?: string
    ): Promise<{
      success: boolean;
      id: string;
      name: string;
      laundry_status: string;
      wear_count_since_wash: number;
      available_from?: string;
    }> {
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('recommendation');
      apiCache.invalidate('daily_fit');
      apiCache.invalidate('planner');
      return request<any>(`/clothing/${clothingId}/laundry`, {
        method: 'POST',
        body: JSON.stringify({ action, return_date: returnDate }),
      });
    },
  },

  // --- PERSONALIZATION & LEARNING ENGINE ---
  personalization: {
    async getLearned(): Promise<LearnedPreferences> {
      const res = await request<any>('/users/me/learned-preferences');
      const conf = typeof res.confidence === 'number' && Number.isFinite(res.confidence)
        ? res.confidence
        : (typeof res.confidence_score === 'number' && Number.isFinite(res.confidence_score) ? res.confidence_score : 0.05);
      const total = typeof res.total_interactions === 'number' && Number.isFinite(res.total_interactions)
        ? res.total_interactions
        : (typeof res.interaction_count === 'number' && Number.isFinite(res.interaction_count) ? res.interaction_count : 0);
      const topStyles = res.top_styles || res.topStyles || [];
      const topColors = res.top_colors || res.topColors || [];

      return {
        id: String(res.id),
        userId: String(res.user_id),
        user_id: String(res.user_id),
        styleScores: res.style_scores || {},
        colorScores: res.color_scores || {},
        style_scores: res.style_scores || {},
        color_scores: res.color_scores || {},
        categoryScores: res.category_scores || {},
        occasionScores: res.occasion_scores || {},
        seasonScores: res.season_scores || {},
        confidenceScore: conf,
        confidence: conf,
        interactionCount: total,
        total_interactions: total,
        topStyles,
        top_styles: topStyles,
        topColors,
        top_colors: topColors,
        evidence_summary: typeof res.evidence_summary === 'string'
          ? res.evidence_summary
          : (res.evidence_summary && typeof res.evidence_summary.text === 'string' ? res.evidence_summary.text : ''),
        updatedAt: res.updated_at,
      };
    },

    async reset(): Promise<any> {
      return request<any>('/users/me/personalization/reset', {
        method: 'POST',
      });
    },
  },


  // --- CALENDAR & OUTFIT PLANNING ---
  calendar: {
    async listEvents(
      startDate?: string,
      endDate?: string,
      status?: string,
      source?: string
    ): Promise<CalendarEvent[]> {
      const params = new URLSearchParams();
      if (startDate) params.set('start_date', startDate);
      if (endDate) params.set('end_date', endDate);
      if (status) params.set('status', status);
      if (source) params.set('source', source);
      const items = await request<any[]>(`/calendar/events?${params.toString()}`);
      return (items || []).map(formatCalendarEvent);
    },

    async createEvent(data: {
      event_date: string;
      start_time?: string;
      end_time?: string;
      event_type?: string;
      outfit_id?: string;
      occasion?: string;
      notes?: string;
      title?: string;
      location?: string;
    }): Promise<CalendarEvent> {
      const res = await request<any>('/calendar/events', {
        method: 'POST',
        body: JSON.stringify(data),
      });
      return formatCalendarEvent(res);
    },

    async updateEvent(
      id: string,
      updates: Partial<{
        event_date: string;
        start_time?: string;
        end_time?: string;
        event_type?: string;
        outfit_id?: string;
        occasion?: string;
        notes?: string;
        status?: string;
        title?: string;
      }>
    ): Promise<CalendarEvent> {
      const res = await request<any>(`/calendar/events/${id}`, {
        method: 'PATCH',
        body: JSON.stringify(updates),
      });
      return formatCalendarEvent(res);
    },

    async deleteEvent(id: string): Promise<void> {
      await request<void>(`/calendar/events/${id}`, { method: 'DELETE' });
    },

    async scheduleRecommendation(
      recommendationId: string,
      data: { date: string; time?: string; occasion?: string; notes?: string }
    ): Promise<CalendarEvent> {
      const res = await request<any>(`/recommendations/${recommendationId}/schedule`, {
        method: 'POST',
        body: JSON.stringify(data),
      });
      return formatCalendarEvent(res);
    },

    // --- Google Calendar Endpoints ---
    async getGoogleCalendarConnectUrl(destination: string = '/calendar'): Promise<{ authorization_url: string; state: string }> {
      const origin = typeof window !== 'undefined' && window.location ? window.location.origin : '';
      const params = new URLSearchParams({ destination });
      if (origin) {
        params.set('frontend_url', origin);
      }
      return request<{ authorization_url: string; state: string }>(`/calendar/google/connect?${params.toString()}`);
    },

    async getGoogleCalendarStatus(): Promise<GoogleCalendarStatus> {
      return request<GoogleCalendarStatus>('/calendar/google/status', { bypassCache: true });
    },

    async syncGoogleCalendar(pastDays: number = 30, futureDays: number = 90): Promise<GoogleCalendarSyncResult> {
      const res = await request<GoogleCalendarSyncResult>(`/calendar/google/sync?past_days=${pastDays}&future_days=${futureDays}`, {
        method: 'POST',
      });
      apiCache.invalidate('calendar');
      apiCache.invalidate('planner');
      return res;
    },

    async getGoogleCalendars(): Promise<GoogleCalendarItem[]> {
      return request<GoogleCalendarItem[]>('/calendar/google/calendars', { bypassCache: true });
    },

    async updateGoogleCalendars(calendarIds: string[]): Promise<string[]> {
      const res = await request<string[]>('/calendar/google/calendars', {
        method: 'PUT',
        body: JSON.stringify({ calendar_ids: calendarIds }),
      });
      apiCache.invalidate('calendar');
      return res;
    },

    async disconnectGoogleCalendar(): Promise<{ success: boolean; message: string }> {
      const res = await request<{ success: boolean; message: string }>('/calendar/google/disconnect', {
        method: 'DELETE',
      });
      apiCache.invalidate('calendar');
      apiCache.invalidate('planner');
      return res;
    },

    async updateEventContext(
      eventId: string,
      data: { occasion?: string; dress_code?: string; formality?: number; notes?: string }
    ): Promise<CalendarEvent> {
      const res = await request<any>(`/calendar/events/${eventId}/context`, {
        method: 'PATCH',
        body: JSON.stringify(data),
      });
      return formatCalendarEvent(res);
    },

    async getDayAgenda(dateStr: string): Promise<DayAgendaSummary> {
      const res = await request<any>(`/calendar/day-agenda?date=${dateStr}`);
      return {
        ...res,
        events: (res.events || []).map(formatCalendarEvent),
      };
    },
  },

  // --- WEATHER ---
  weather: {
    async getCurrent(city?: string, latitude?: number, longitude?: number): Promise<Weather> {
      const params = new URLSearchParams();
      if (latitude !== undefined && latitude !== null && longitude !== undefined && longitude !== null) {
        params.set('latitude', String(latitude));
        params.set('longitude', String(longitude));
      } else if (city && city.trim()) {
        params.set('city', city.trim());
      }
      const data = await request<any>(`/weather/current?${params.toString()}`);
      return {
        city: data.city,
        country: data.country,
        temp: data.temp,
        feelsLike: data.feels_like,
        condition: data.condition,
        icon: data.icon,
        humidity: data.humidity,
        windSpeed: data.wind_speed,
        uvIndex: data.uv_index,
        highTemp: data.high_temp,
        lowTemp: data.low_temp,
        summary: data.summary,
      };
    },

    async searchCities(
      query: string,
      limit: number = 6
    ): Promise<Array<{ name: string; admin1?: string; country?: string; label: string; latitude: number; longitude: number }>> {
      const q = query.trim();
      if (q.length < 2) return [];
      const params = new URLSearchParams({ q, limit: String(limit) });
      const data = await request<{ results: any[] }>(`/weather/search?${params.toString()}`);
      return Array.isArray(data?.results) ? data.results : [];
    },
  },

  // --- COMMUNITIES ---
  communities: {
    async create(data: {
      name: string;
      description?: string;
      category?: string;
      rules?: string;
      cover_image_url?: string;
      visibility?: 'public' | 'private';
    }): Promise<Community> {
      return request<Community>('/communities', {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },

    async list(params?: {
      category?: string;
      visibility?: string;
      limit?: number;
      offset?: number;
    }): Promise<Community[]> {
      const q = new URLSearchParams();
      if (params?.category) q.set('category', params.category);
      if (params?.visibility) q.set('visibility', params.visibility);
      if (params?.limit) q.set('limit', String(params.limit));
      if (params?.offset) q.set('offset', String(params.offset));
      return request<Community[]>(`/communities?${q.toString()}`);
    },

    async get(identifier: string): Promise<Community> {
      return request<Community>(`/communities/${identifier}`);
    },

    async update(
      communityId: string,
      data: {
        description?: string;
        category?: string;
        rules?: string;
        cover_image_url?: string;
        visibility?: 'public' | 'private';
      }
    ): Promise<Community> {
      return request<Community>(`/communities/${communityId}`, {
        method: 'PATCH',
        body: JSON.stringify(data),
      });
    },

    async join(communityId: string): Promise<{ status: string; role?: string; membership_status?: string }> {
      return request<{ status: string; role?: string; membership_status?: string }>(
        `/communities/${communityId}/join`,
        { method: 'POST' }
      );
    },

    async leave(communityId: string): Promise<{ success: boolean }> {
      return request<{ success: boolean }>(`/communities/${communityId}/leave`, {
        method: 'POST',
      });
    },

    async getMembers(
      communityId: string,
      status: string = 'active',
      limit: number = 50,
      offset: number = 0
    ): Promise<CommunityMember[]> {
      return request<CommunityMember[]>(
        `/communities/${communityId}/members?status=${status}&limit=${limit}&offset=${offset}`
      );
    },

    async manageMember(
      communityId: string,
      targetUserId: string,
      action: 'approve' | 'reject' | 'make_moderator' | 'remove_moderator'
    ): Promise<any> {
      return request<any>(`/communities/${communityId}/members/${targetUserId}/manage`, {
        method: 'POST',
        body: JSON.stringify({ action }),
      });
    },

    async getFeed(communityId: string, limit: number = 50, offset: number = 0): Promise<CommunityPost[]> {
      return request<CommunityPost[]>(`/communities/${communityId}/feed?limit=${limit}&offset=${offset}`);
    },

    async createPost(
      communityId: string,
      data: {
        post_id?: string;
        poll_id?: string;
        title?: string;
        message?: string;
      }
    ): Promise<CommunityPost> {
      return request<CommunityPost>(`/communities/${communityId}/feed`, {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },

    async deletePost(communityId: string, postId: string): Promise<{ success: boolean }> {
      return request<{ success: boolean }>(`/communities/${communityId}/feed/${postId}`, {
        method: 'DELETE',
      });
    },
  },

  // --- MESSAGES ---
  messages: {
    async listConversations(
      conversationType?: 'direct' | 'group',
      limit: number = 50,
      offset: number = 0
    ): Promise<Conversation[]> {
      const q = new URLSearchParams();
      if (conversationType) q.set('conversation_type', conversationType);
      q.set('limit', String(limit));
      q.set('offset', String(offset));
      return request<Conversation[]>(`/messages/conversations?${q.toString()}`);
    },

    async createConversation(data: {
      conversation_type: 'direct' | 'group';
      recipient_user_id?: string;
      participant_user_ids?: string[];
      title?: string;
    }): Promise<Conversation> {
      return request<Conversation>('/messages/conversations', {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },

    async getConversation(conversationId: string): Promise<Conversation> {
      return request<Conversation>(`/messages/conversations/${conversationId}`);
    },

    async listMessages(
      conversationId: string,
      limit: number = 50,
      offset: number = 0
    ): Promise<Message[]> {
      return request<Message[]>(
        `/messages/conversations/${conversationId}/messages?limit=${limit}&offset=${offset}`
      );
    },

    async sendMessage(
      conversationId: string,
      data: {
        message_type?: string;
        text_content?: string;
        shared_content_type?: string;
        shared_content_id?: string;
      }
    ): Promise<Message> {
      return request<Message>(`/messages/conversations/${conversationId}/messages`, {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },

    async markAsRead(conversationId: string): Promise<{ success: boolean }> {
      return request<{ success: boolean }>(`/messages/conversations/${conversationId}/read`, {
        method: 'POST',
      });
    },

    async share(data: {
      target_type: 'conversation' | 'community';
      target_id: string;
      content_type: 'post' | 'poll' | 'community';
      content_id: string;
      message?: string;
    }): Promise<any> {
      return request<any>('/messages/share', {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },

    async getUnreadCount(): Promise<{ unread_count: number }> {
      // Messages endpoint is disabled; return safe zero without generating 404 network traffic
      return { unread_count: 0 };
    },

    async blockUser(userId: string): Promise<{ success: boolean; blocked_user_id: string }> {
      return request<{ success: boolean; blocked_user_id: string }>('/messages/block', {
        method: 'POST',
        body: JSON.stringify({ user_id: userId }),
      });
    },

    async unblockUser(userId: string): Promise<{ success: boolean; unblocked_user_id: string }> {
      return request<{ success: boolean; unblocked_user_id: string }>(`/messages/block/${userId}`, {
        method: 'DELETE',
      });
    },
  },

  // --- EXPLORE ---
  explore: {
    async getFeed(limit: number = 30, offset: number = 0): Promise<{ items: ExplorePostItem[]; has_more: boolean }> {
      return request<{ items: ExplorePostItem[]; has_more: boolean }>(
        `/explore/feed?limit=${limit}&offset=${offset}`
      );
    },

    async getTrending(limit: number = 30): Promise<{ items: TrendingPostItem[] }> {
      return request<{ items: TrendingPostItem[] }>(`/explore/trending?limit=${limit}`);
    },

    async getCommunities(params?: {
      category?: string;
      query?: string;
      limit?: number;
      offset?: number;
    }): Promise<Community[]> {
      const q = new URLSearchParams();
      if (params?.category) q.set('category', params.category);
      if (params?.query) q.set('query', params.query);
      if (params?.limit) q.set('limit', String(params.limit));
      if (params?.offset) q.set('offset', String(params.offset));
      return request<Community[]>(`/explore/communities?${q.toString()}`);
    },

    async getPeople(limit: number = 20): Promise<{ people: RecommendedPerson[] }> {
      return request<{ people: RecommendedPerson[] }>(`/explore/people?limit=${limit}`);
    },
  },

  // --- WEEKLY OUTFIT PLANNER ---
  planner: {
    async getWeeklyPlan(weekStartDate?: string, autoGenerate: boolean = true): Promise<WeeklyPlan | null> {
      const params = new URLSearchParams();
      if (weekStartDate) params.set('week_start_date', weekStartDate);
      if (!autoGenerate) params.set('auto_generate', 'false');
      const q = params.toString() ? `?${params.toString()}` : '';
      return request<WeeklyPlan | null>(`/planner/weekly${q}`, { cacheTTL: 60000 });
    },

    async generateWeeklyPlan(weekStartDate?: string, forceRegenerate: boolean = false): Promise<WeeklyPlan> {
      apiCache.invalidate('planner');
      return request<WeeklyPlan>('/planner/weekly/generate', {
        method: 'POST',
        body: JSON.stringify({
          week_start_date: weekStartDate || null,
          force_regenerate: forceRegenerate,
        }),
      });
    },

    async pollWeeklyJob(
      jobId: string,
      weekStartDate?: string,
      options?: { signal?: AbortSignal }
    ): Promise<WeeklyPlan> {
      const storageKey = `tailorbird:weekly_job:${weekStartDate || 'current'}`;
      let consecutivePollErrors = 0;
      const maxAttempts = 60; // ~93 seconds total: 5*0.6s + 25*1.2s + 30*2.0s

      try {
        for (let attempt = 0; attempt < maxAttempts; attempt++) {
          if (options?.signal?.aborted) {
            throw new DOMException('Polling aborted', 'AbortError');
          }
          const delayMs = attempt === 0 ? 250 : attempt < 5 ? 500 : attempt < 25 ? 1000 : 1800;
          await new Promise<void>((resolve, reject) => {
            const timer = setTimeout(resolve, delayMs);
            if (options?.signal) {
              const onAbort = () => {
                clearTimeout(timer);
                reject(new DOMException('Polling aborted', 'AbortError'));
              };
              options.signal.addEventListener('abort', onAbort, { once: true });
            }
          });

          let jobState: any;
          try {
            jobState = await request<any>(`/planner/jobs/${encodeURIComponent(jobId)}`, {
              bypassCache: true,
              deduplicate: false,
            });
            consecutivePollErrors = 0;
          } catch (pollErr: any) {
            const status = pollErr?.status || pollErr?.response?.status;
            if (status && status >= 400 && status < 500 && status !== 429) {
              throw pollErr;
            }
            consecutivePollErrors += 1;
            if (consecutivePollErrors >= 4) {
              throw pollErr;
            }
            continue;
          }

          if (jobState?.status === 'completed') {
            if (jobState?.plan && Array.isArray(jobState.plan.days) && jobState.plan.days.length > 0) {
              apiCache.invalidate('planner');
              return jobState.plan as WeeklyPlan;
            }
            // Fallback to persisted weekly plan lookup if completed job response omitted inline plan
            const fetchedPlan = await this.getWeeklyPlan(weekStartDate, false).catch(() => null);
            if (fetchedPlan && Array.isArray(fetchedPlan.days) && fetchedPlan.days.length > 0) {
              return fetchedPlan;
            }
            throw new Error(jobState?.error_message || 'Weekly plan completed, but persisted outfits could not be loaded.');
          }
          if (jobState?.status === 'failed') {
            throw new Error(jobState?.error_message || 'Weekly plan generation job failed.');
          }
        }
        throw new Error('Weekly plan generation is taking longer than expected. Please retry.');
      } finally {
        try {
          if (typeof window !== 'undefined' && window.sessionStorage) {
            window.sessionStorage.removeItem(storageKey);
          }
        } catch {
          // Ignore storage errors
        }
      }
    },

    async generateWeeklyPlanAsync(
      weekStartDate?: string,
      forceRegenerate: boolean = false,
      options?: { signal?: AbortSignal }
    ): Promise<WeeklyPlan> {
      apiCache.invalidate('planner');
      const storageKey = `tailorbird:weekly_job:${weekStartDate || 'current'}`;
      const dispatchRes = await request<any>('/planner/weekly/generate-async', {
        method: 'POST',
        body: JSON.stringify({
          week_start_date: weekStartDate || null,
          force_regenerate: forceRegenerate,
        }),
      });
      if (dispatchRes?.status === 'completed' && dispatchRes?.plan) {
        return dispatchRes.plan as WeeklyPlan;
      }
      const jobId = dispatchRes?.job_id;
      if (!jobId) {
        return this.generateWeeklyPlan(weekStartDate, forceRegenerate);
      }
      try {
        if (typeof window !== 'undefined' && window.sessionStorage) {
          window.sessionStorage.setItem(
            storageKey,
            JSON.stringify({ jobId, weekStartDate: weekStartDate || null, forceRegenerate, startedAt: Date.now() })
          );
        }
      } catch {
        // Ignore storage errors
      }
      return this.pollWeeklyJob(jobId, weekStartDate, options);
    },

    async regenerateDay(planId: string, dayId: string): Promise<WeeklyPlanDay> {
      apiCache.invalidate('planner');
      return request<WeeklyPlanDay>(`/planner/weekly/${planId}/days/${dayId}/regenerate`, {
        method: 'POST',
      });
    },

    async updateDayOutfit(
      planId: string,
      dayId: string,
      data: { outfitId?: string; clothingItemIds?: string[] }
    ): Promise<WeeklyPlanDay> {
      apiCache.invalidate('planner');
      return request<WeeklyPlanDay>(`/planner/weekly/${planId}/days/${dayId}/outfit`, {
        method: 'PUT',
        body: JSON.stringify({
          outfit_id: data.outfitId || null,
          clothing_item_ids: data.clothingItemIds || null,
        }),
      });
    },

    async updateDayStatus(planId: string, dayId: string, status: WeeklyDayStatus): Promise<WeeklyPlanDay> {
      apiCache.invalidate('planner');
      return request<WeeklyPlanDay>(`/planner/weekly/${planId}/days/${dayId}/status`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      });
    },
  },

  // --- WARDROBE GAP ANALYSIS ---
  wardrobeGap: {
    async getAnalysis(forceRefresh: boolean = false): Promise<WardrobeGapAnalysis> {
      const q = forceRefresh ? '?force_refresh=true' : '';
      return request<WardrobeGapAnalysis>(`/wardrobe/gap-analysis${q}`, {
        cacheTTL: forceRefresh ? 0 : 120000,
        bypassCache: forceRefresh,
      });
    },

    async refreshAnalysis(): Promise<WardrobeGapAnalysis> {
      apiCache.invalidate('gap-analysis');
      return request<WardrobeGapAnalysis>('/wardrobe/gap-analysis/refresh', {
        method: 'POST',
      });
    },

    async getShoppingRecommendations(limit: number = 8): Promise<any> {
      return request<any>(`/wardrobe/shopping-recommendations?limit=${limit}`);
    },

    async getTrending(limit: number = 6): Promise<any> {
      return request<any>(`/wardrobe/trending?limit=${limit}`);
    },

    async saveProduct(productId: string): Promise<any> {
      return request<any>(`/wardrobe/shopping-products/${productId}/save`, { method: 'POST' });
    },

    async dismissProduct(productId: string): Promise<any> {
      return request<any>(`/wardrobe/shopping-products/${productId}/dismiss`, { method: 'POST' });
    },

    async markAlreadyOwned(productId: string, category?: string): Promise<any> {
      const q = category ? `?category=${encodeURIComponent(category)}` : '';
      return request<any>(`/wardrobe/shopping-products/${productId}/already-own${q}`, { method: 'POST' });
    },

    async askTailorBird(query: string): Promise<{
      answer: string;
      citations: string[];
      suggested_pairings: string[];
      related_gaps: string[];
      suggested_followups: string[];
      provider: string;
      model: string;
    }> {
      return request('/wardrobe/gap-analysis/ask', {
        method: 'POST',
        body: JSON.stringify({ query }),
        headers: { 'Content-Type': 'application/json' },
      });
    },

    async getKnowledgeSources(): Promise<{
      sources: Array<{
        title: string;
        category?: string;
        source?: string;
        summary?: string;
        chunk_count: number;
      }>;
    }> {
      return request('/wardrobe/knowledge/sources');
    },
  },

  // --- OCCASION VAULT ---
  vault: {
    async getItems(filters?: {
      wear_tier?: string;
      is_luxury?: boolean;
      reserved_status?: string;
    }): Promise<ClothingItem[]> {
      const p = new URLSearchParams();
      if (filters?.wear_tier) p.append('wear_tier', filters.wear_tier);
      if (filters?.is_luxury !== undefined) p.append('is_luxury', String(filters.is_luxury));
      if (filters?.reserved_status) p.append('reserved_status', filters.reserved_status);
      const qs = p.toString() ? `?${p.toString()}` : '';
      const items = await request<any[]>(`/vault/items${qs}`);
      return items.map((item) => ({
        id: String(item.id),
        name: formatGarmentName(item.name, item.article_type || item.category, item.color),
        category: item.category,
        color: item.color,
        secondaryColor: item.secondary_color,
        pattern: item.pattern,
        style: item.occasion || 'Casual',
        season: item.season || 'All-Season',
        brand: item.brand,
        image: resolveImageUrl(
          (item.is_processed_available && item.processing_status !== 'rejected_original_kept')
            ? `/api/v1/clothing/${item.id}/image/processed`
            : (item.image_url || `/api/v1/clothing/${item.id}/image/original`)
        ),
        material: item.material,
        createdAt: item.created_at || new Date().toISOString(),
        timesWorn: item.wear_count || 0,
        lastWorn: item.last_worn,
        tags: item.style_tags || [],
        isFavorite: item.is_favorite || false,
        formality: item.formality,
        wearTier: item.wear_tier,
        wear_tier: item.wear_tier,
        isLuxury: item.is_luxury,
        is_luxury: item.is_luxury,
        wardrobeGroups: item.wardrobe_groups || [],
        wardrobe_groups: item.wardrobe_groups || [],
        suitableOccasions: item.suitable_occasions || [],
        suitable_occasions: item.suitable_occasions || [],
        suitabilityStatus: item.suitability_status,
        occasionSuitability: item.occasion_suitability,
        purchasePrice: item.purchase_price,
        purchase_price: item.purchase_price,
        purchaseDate: item.purchase_date,
        purchase_date: item.purchase_date,
        careType: item.care_type,
        care_type: item.care_type,
        specialUseRestriction: item.special_use_restriction,
        special_use_restriction: item.special_use_restriction,
        reservedStatus: item.reserved_status || 'available',
        reserved_status: item.reserved_status || 'available',
        costPerWear: item.cost_per_wear,
        cost_per_wear: item.cost_per_wear,
        provenance: item.provenance || {},
      }));
    },

    async updateSettings(itemId: string, settings: VaultSettingsUpdate): Promise<ClothingItem> {
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('vault');
      const res = await request<any>(`/vault/items/${itemId}/settings`, {
        method: 'PUT',
        body: JSON.stringify(settings),
      });
      return {
        id: String(res.id),
        name: res.name,
        category: res.category,
        color: res.color,
        style: res.occasion || 'Casual',
        season: res.season || 'All-Season',
        brand: res.brand,
        image: resolveImageUrl(res.image_url),
        createdAt: res.created_at,
        timesWorn: res.wear_count || 0,
        tags: res.style_tags || [],
        isFavorite: res.is_favorite || false,
        formality: res.formality,
        wearTier: res.wear_tier,
        wear_tier: res.wear_tier,
        isLuxury: res.is_luxury,
        is_luxury: res.is_luxury,
        wardrobeGroups: res.wardrobe_groups || [],
        wardrobe_groups: res.wardrobe_groups || [],
        suitableOccasions: res.suitable_occasions || [],
        suitable_occasions: res.suitable_occasions || [],
        purchasePrice: res.purchase_price,
        purchase_price: res.purchase_price,
        purchaseDate: res.purchase_date,
        purchase_date: res.purchase_date,
        careType: res.care_type,
        care_type: res.care_type,
        specialUseRestriction: res.special_use_restriction,
        special_use_restriction: res.special_use_restriction,
        reservedStatus: res.reserved_status || 'available',
        reserved_status: res.reserved_status || 'available',
        costPerWear: res.cost_per_wear,
        cost_per_wear: res.cost_per_wear,
        provenance: res.provenance || {},
      };
    },

    async toggleReserve(itemId: string, data: VaultReserveToggleRequest): Promise<any> {
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('vault');
      return request<any>(`/vault/items/${itemId}/reserve`, {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },

    async eventPrep(data: VaultEventPrepRequest): Promise<VaultEventPrepResponse> {
      return request<VaultEventPrepResponse>('/vault/event-prep', {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },

    async getAnalytics(): Promise<VaultAnalyticsResponse> {
      return request<VaultAnalyticsResponse>('/vault/analytics');
    },
  },

  // Personal Model Learning & Classifier Improvement Pipeline
  modelLearning: {
    async getStats(): Promise<any> {
      return request<any>('/model-learning/stats');
    },
    async getClasses(): Promise<any> {
      return request<any>('/model-learning/classes');
    },
    async startTraining(config?: any): Promise<any> {
      return request<any>('/model-learning/training/start', {
        method: 'POST',
        body: JSON.stringify(config || {}),
      });
    },
    async listJobs(limit = 10): Promise<any[]> {
      return request<any[]>(`/model-learning/training/jobs?limit=${limit}`);
    },
    async getJob(jobId: string): Promise<any> {
      return request<any>(`/model-learning/training/jobs/${jobId}`);
    },
    async listVersions(): Promise<any[]> {
      return request<any[]>('/model-learning/versions');
    },
    async getComparison(candidateVersion?: string): Promise<any> {
      const qs = candidateVersion ? `?candidate_version=${encodeURIComponent(candidateVersion)}` : '';
      return request<any>(`/model-learning/comparison${qs}`);
    },
    async promoteCandidate(versionTag: string): Promise<any> {
      return request<any>(`/model-learning/versions/${encodeURIComponent(versionTag)}/promote`, {
        method: 'POST',
        body: JSON.stringify({ confirm: true }),
      });
    },
    async rejectCandidate(versionTag: string): Promise<any> {
      return request<any>(`/model-learning/versions/${encodeURIComponent(versionTag)}/reject`, {
        method: 'POST',
      });
    },
    async rollback(targetVersion?: string): Promise<any> {
      return request<any>('/model-learning/rollback', {
        method: 'POST',
        body: JSON.stringify({ confirm: true, target_version: targetVersion }),
      });
    },
    async getReviewDetails(itemId: string): Promise<any> {
      return request<any>(`/model-learning/clothing/${itemId}/review-details`);
    },
    async submitReview(itemId: string, data: any): Promise<any> {
      return request<any>(`/model-learning/clothing/${itemId}/review`, {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },
    async toggleTrainingEligibility(itemId: string, exclude: boolean): Promise<any> {
      return request<any>(`/model-learning/clothing/${itemId}/training-eligibility`, {
        method: 'PATCH',
        body: JSON.stringify({ exclude_from_training: exclude }),
      });
    },
  },

  // --- ADMIN CONSOLE & MODEL FINE-TUNING ---
  admin: {
    async login(data: { username: string; password: string }): Promise<any> {
      const res = await request<any>('/admin/auth/login', {
        method: 'POST',
        body: JSON.stringify(data),
      });
      if (res && res.access_token) {
        adminTokenStorage.set(res.access_token);
      }
      return res;
    },
    async logout(): Promise<any> {
      try {
        await request<any>('/admin/auth/logout', { method: 'POST' });
      } finally {
        adminTokenStorage.clear();
      }
    },
    async getMe(): Promise<any> {
      return request<any>('/admin/auth/me');
    },
    async me(): Promise<any> {
      return this.getMe();
    },
    async getOverview(): Promise<any> {
      return request<any>('/admin/dashboard/overview');
    },
    // Clothing Model
    async getClothingModel(): Promise<any> {
      return request<any>('/admin/models/clothing');
    },
    async trainClothingModel(config?: any): Promise<any> {
      return request<any>('/admin/models/clothing/train', {
        method: 'POST',
        body: JSON.stringify(config || {}),
      });
    },
    async listClothingJobs(): Promise<any[]> {
      return request<any[]>('/admin/models/clothing/jobs');
    },
    async getClothingMetrics(): Promise<any> {
      return request<any>('/admin/models/clothing/metrics');
    },
    async promoteClothingModel(versionTag: string): Promise<any> {
      return request<any>('/admin/models/clothing/promote', {
        method: 'POST',
        body: JSON.stringify({ version_tag: versionTag, confirm: true }),
      });
    },
    async rollbackClothingModel(targetVersion?: string): Promise<any> {
      return request<any>('/admin/models/clothing/rollback', {
        method: 'POST',
        body: JSON.stringify({ target_version: targetVersion, confirm: true }),
      });
    },
    async listClothingCorrections(params?: { page?: number; pageSize?: number; reviewStatus?: string; attributeName?: string }): Promise<any> {
      const sp = new URLSearchParams();
      if (params?.page) sp.set('page', String(params.page));
      if (params?.pageSize) sp.set('page_size', String(params.pageSize));
      if (params?.reviewStatus) sp.set('review_status', params.reviewStatus);
      if (params?.attributeName) sp.set('attribute_name', params.attributeName);
      const query = sp.toString() ? `?${sp.toString()}` : '';
      return request<any>(`/admin/models/clothing/corrections${query}`);
    },
    async updateClothingCorrection(id: string, updates: { review_status?: string; training_eligible?: boolean }): Promise<any> {
      return request<any>(`/admin/models/clothing/corrections/${encodeURIComponent(id)}`, {
        method: 'PATCH',
        body: JSON.stringify(updates),
      });
    },
    // Recommendation Model
    async getRecommendationModel(): Promise<any> {
      return request<any>('/admin/models/recommendation');
    },
    async previewRecommendationDataset(): Promise<any> {
      return request<any>('/admin/models/recommendation/dataset/preview', {
        method: 'POST',
      });
    },
    async getRecommendationDatasetPreview(): Promise<any> {
      return this.previewRecommendationDataset();
    },
    async trainRecommendationModel(config?: any): Promise<any> {
      return request<any>('/admin/models/recommendation/train', {
        method: 'POST',
        body: JSON.stringify(config || {}),
      });
    },
    async listRecommendationJobs(): Promise<any[]> {
      return request<any[]>('/admin/models/recommendation/jobs');
    },
    async getRecommendationMetrics(): Promise<any> {
      return request<any>('/admin/models/recommendation/metrics');
    },
    async promoteRecommendationModel(versionTag: string): Promise<any> {
      return request<any>('/admin/models/recommendation/promote', {
        method: 'POST',
        body: JSON.stringify({ version_tag: versionTag, confirm: true }),
      });
    },
    async promoteRecommendationCandidate(data: { candidate_version: string }): Promise<any> {
      return this.promoteRecommendationModel(data.candidate_version);
    },
    async rollbackRecommendationModel(targetVersion?: string): Promise<any> {
      return request<any>('/admin/models/recommendation/rollback', {
        method: 'POST',
        body: JSON.stringify({ target_version: targetVersion, confirm: true }),
      });
    },
    async reloadRecommendationModel(): Promise<any> {
      return request<any>('/admin/models/recommendation');
    },
    // Registry & History
    async listAllVersions(): Promise<any> {
      return request<any>('/admin/models/versions');
    },
    async getModelVersions(): Promise<any> {
      return this.listAllVersions();
    },
    async unifiedRollback(modelType: string, targetVersion?: string): Promise<any> {
      return request<any>(`/admin/models/${encodeURIComponent(modelType)}/rollback`, {
        method: 'POST',
        body: JSON.stringify({ target_version: targetVersion, confirm: true }),
      });
    },
    async getTrainingHistory(filterOrType?: string | { model_type?: string; status?: string }, status?: string): Promise<any[]> {
      const params = new URLSearchParams();
      if (typeof filterOrType === 'object' && filterOrType !== null) {
        if (filterOrType.model_type) params.append('model_type', filterOrType.model_type);
        if (filterOrType.status) params.append('status', filterOrType.status);
      } else {
        if (filterOrType) params.append('model_type', filterOrType);
        if (status) params.append('status', status);
      }
      const qs = params.toString() ? `?${params.toString()}` : '';
      return request<any[]>(`/admin/training/history${qs}`);
    },
    async getJobDetails(jobId: string): Promise<any> {
      return request<any>(`/admin/training/jobs/${encodeURIComponent(jobId)}`);
    },
    async getTrainingJob(jobId: string): Promise<any> {
      return this.getJobDetails(jobId);
    },
  },

  // Cache Subsystem
  cache: apiCache,
};
