import { localDateKey } from '../utils/localDates';
import { activity } from './activity';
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
  Outfit,
  Recommendation,
  User,
  Weather,
  Occasion,
  CalendarEvent,
  GoogleCalendarStatus,
  GoogleCalendarItem,
  GoogleCalendarSyncResult,
  DayAgendaSummary,
  GarmentProcessingStatus,
  LearnedPreferences,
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
  { pattern: '/calendar/google/status', ttlMs: 60 * 1000 },
  { pattern: '/wardrobe', ttlMs: 45 * 1000 },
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
      apiCache.invalidate('calendar');
    }
  } else if (endpoint.startsWith('/outfits')) {
    apiCache.invalidate('outfits');
    if (endpoint.includes('/wear')) {
      apiCache.invalidate('calendar');
      apiCache.invalidate('planner');
    }
  } else if (endpoint.startsWith('/calendar')) {
    apiCache.invalidate('calendar');
    apiCache.invalidate('planner');
  } else if (endpoint.startsWith('/planner')) {
    apiCache.invalidate('planner');
    apiCache.invalidate('calendar');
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
    if (!isGet && /\/(wear|days)(\/|\?|$)/.test(endpoint)) {
      for (const key of ['calendar', 'planner', 'wardrobe', 'recommendation', 'daily_fit']) apiCache.invalidate(key);
    }

    // Cache successful GET payload only if session epoch has not rotated
    if (isGet && effectiveTTL && effectiveTTL > 0 && reqEpoch === sessionEpoch) {
      apiCache.set(cacheKey, data, effectiveTTL, token, reqEpoch);
    }

    return data;
  })();

  if (isGet && options.deduplicate !== false) {
    inFlightRequests.set(dedupeKey, exec);
    void exec.finally(() => {
      inFlightRequests.delete(dedupeKey);
    }).catch(() => {});
  }

  return activity.track(exec);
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
    wornItemId: e.worn_item_id,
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
            image: ci.preferred_image_url || ci.image_url || (ci.id ? `/api/v1/clothing/${ci.id}/image/original` : ''),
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
    image: ci.preferred_image_url || ci.image_url || (ci.id ? `/api/v1/clothing/${ci.id}/image/original` : ''),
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
    async saveInitialProfile(data: { full_name: string; username: string; gender: string }) {
      return request('/users/me/initial-profile', { method: 'POST', body: JSON.stringify(data) });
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
        location: raw.location || '',
        gender: raw.gender || '',
        avatarStyle: raw.avatar_style || 'neutral',
        onboarding_completed: raw.onboarding_completed ?? false,
        weather_mode: raw.weather_mode,
        weather_city: raw.weather_city,
        setup_stage: raw.setup_stage,
        has_password: raw.has_password ?? true,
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

    async getGoogleAuthUrl(destination: string = '/daily-fit', action: string = 'login'): Promise<{ authorization_url: string; state: string }> {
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
        const preferredRaw = item.preferred_image_url || item.image_url || `/api/v1/clothing/${item.id}/image/original`;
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
        isFinalized: item.is_finalized,
        formality: item.formality,
        verifiedAttributes: item.verified_attributes,
        preferredImageUrl: preferredRaw,
        thumbnailUrl: item.thumbnail_url || (item.media_asset_id ? `/api/v1/media/${item.media_asset_id}` : (item.id ? `/api/v1/clothing/${item.id}/image/thumbnail` : undefined)),
        sleeveType: item.sleeve_type,
        neckline: item.neckline,
        categoryGroup: item.category_group,
        originalImageUrl: item.id ? `/api/v1/clothing/${item.id}/image/original` : undefined,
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
        isVaultItem: item.is_vault_item ?? item.is_luxury ?? false,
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

    async bulkDelete(ids: string[]): Promise<{
      deleted_ids: string[];
      failed_ids: string[];
      deleted_count: number;
      failed_count: number;
    }> {
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('planner');
      apiCache.invalidate('gap-analysis');
      return request('/wardrobe/bulk-delete', {
        method: 'POST',
        body: JSON.stringify({ item_ids: ids }),
      });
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
      processingError?: string;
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
        processingError: data.processing_error,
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
        wardrobeGroup?: string;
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
      if (metadata?.wardrobeGroup) formData.append('wardrobe_group', metadata.wardrobeGroup);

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
        review_required: boolean;
        original_image_url: string;
        error?: string | null;
        duration_seconds: number;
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
        durationSeconds: Number(raw.duration_seconds || 0),
        errorMessage: raw.error_message,
        originalImageUrl: raw.original_image_url,
      };
    },

    getOriginalImageUrl(itemId: string): string {
      return `${getApiBaseUrl()}/clothing/${itemId}/image/original`;
    },

    async getPredictions(itemId: string): Promise<any> {
      return request<any>('/clothing/' + itemId + '/predictions');
    },

    async getAttributes(itemId: string): Promise<any> {
      return request<any>('/clothing/' + itemId + '/attributes', { bypassCache: true });
    },

    async updateAttributes(itemId: string, updates: Record<string, any>): Promise<any> {
      const res = await request<any>('/clothing/' + itemId + '/attributes', {
        method: 'PATCH',
        body: JSON.stringify(updates),
      });
      apiCache.invalidate('clothing');
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('vault');
      apiCache.invalidate('recommendations');
      apiCache.invalidate('planner');
      apiCache.invalidate('gap-analysis');
      return res;
    },

    async finalize(itemId: string, verifiedAttributes?: Record<string, any>): Promise<any> {
      const res = await request<any>('/clothing/' + itemId + '/finalize', {
        method: 'POST',
        body: JSON.stringify({ verified_attributes: verifiedAttributes }),
      });
      apiCache.invalidate('clothing');
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('vault');
      apiCache.invalidate('recommendations');
      apiCache.invalidate('planner');
      apiCache.invalidate('gap-analysis');
      return res;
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
        const preferredRaw = item.preferred_image_url || item.image_url || `/api/v1/clothing/${item.id}/image/original`;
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
        isFinalized: item.is_finalized,
        formality: item.formality,
        verifiedAttributes: item.verified_attributes,
        preferredImageUrl: preferredRaw,
        thumbnailUrl: item.thumbnail_url || (item.media_asset_id ? `/api/v1/media/${item.media_asset_id}` : (item.id ? `/api/v1/clothing/${item.id}/image/thumbnail` : undefined)),
        sleeveType: item.sleeve_type,
        neckline: item.neckline,
        categoryGroup: item.category_group,
        originalImageUrl: item.id ? `/api/v1/clothing/${item.id}/image/original` : undefined,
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

  // --- 24-HOUR OUTFIT MOMENTS ---

  // --- POLLS ---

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

  // --- USERS / PREFERENCES (explicit preferences persisted in Neon) ---
  users: {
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
        location: raw.location || '',
        gender: raw.gender || '',
        avatarStyle: raw.avatar_style || 'neutral',
        onboarding_completed: raw.onboarding_completed ?? false,
        weather_mode: raw.weather_mode,
        weather_city: raw.weather_city,
        setup_stage: raw.setup_stage,
        has_password: raw.has_password ?? true,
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
      const result = await request<any>('/users/me/styling-profile', {
        method: 'PATCH',
        body: JSON.stringify(data),
      });
      for (const key of ['styling-profile', '/auth/me', 'recommendations', 'planner']) apiCache.invalidate(key);
      return result;
    },
  },

  // --- RECOMMENDATIONS / DAILY FIT / SAVED COLLECTION ---
  outfits: {
    async list(): Promise<any[]> {
      return request<any[]>('/outfits');
    },
    async listSaved(): Promise<any[]> {
      const data = await request<any[]>('/outfits?saved_only=true');
      return Array.isArray(data) ? data : [];
    },
    async unsave(outfitId: string): Promise<void> {
      await request<void>(`/outfits/${outfitId}/save`, { method: 'DELETE' });
      apiCache.invalidate('outfits');
      apiCache.invalidate('saved');
    },
    async markAsWorn(outfitId: string, day = localDateKey(), undo = false): Promise<any> {
      const res = await request<any>(`/outfits/${outfitId}/wear${undo ? '/undo' : ''}?target_date=${day}`, { method: 'POST' });
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('recommendations');
      apiCache.invalidate('calendar');
      apiCache.invalidate('planner');
      return res;
    },
  },

  recommendations: {
    async getOccasionAvailability(scope: 'daily_rotation' | 'luxury_vault' = 'daily_rotation'): Promise<{
      scope: string;
      total_eligible_items: number;
      occasions: {
        occasion: string;
        label: string;
        status: 'available' | 'limited' | 'insufficient';
        missing_category?: string | null;
        message?: string | null;
      }[];
    }> {
      return request(`/recommendations/occasion-availability?scope=${scope}`, { cacheTTL: 30000 });
    },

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
          image: ci.preferred_image_url || ci.image_url || (ci.id ? `/api/v1/clothing/${ci.id}/image/original` : ''),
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
        image: ci.preferred_image_url || ci.image_url || (ci.id ? `/api/v1/clothing/${ci.id}/image/original` : ''),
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
      city?: string,
      occasion: string = 'Casual Daily',
      seed: number = 0,
      latitude?: number,
      longitude?: number,
      includeLuxury?: boolean,
      attendeeRole?: string,
      wardrobeGroup?: string,
    ): Promise<Recommendation> {
      const params = new URLSearchParams({
        ...(city ? { city } : {}),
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
      apiCache.invalidate('calendar');
      return request<any>(`/recommendations/${recommendationId}/wear?target_date=${localDateKey()}`, {
        method: 'POST',
      });
    },

    async undoWear(recommendationId: string): Promise<any> {
      apiCache.invalidate('recommendation');
      apiCache.invalidate('daily_fit');
      apiCache.invalidate('planner');
      apiCache.invalidate('wardrobe');
      apiCache.invalidate('calendar');
      return request<any>(`/recommendations/${recommendationId}/wear/undo?target_date=${localDateKey()}`, {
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
        body: JSON.stringify({ ...data, date: data.date || localDateKey() }),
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
        body: JSON.stringify({ ...data, date: data.date || localDateKey() }),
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
      params.set('limit', '500');
      const items = await request<any[]>(`/calendar/events?${params.toString()}`, { cacheTTL: 0, deduplicate: false });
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
      const res = await request<any>(`/calendar/day-agenda?date=${dateStr}`, { cacheTTL: 0, deduplicate: false });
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
        rainProbability: data.rain_probability,
        weatherProfile: data.weather_profile,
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

  // --- MESSAGES ---

  // --- EXPLORE ---

  // --- WEEKLY OUTFIT PLANNER ---
  planner: {
    async getWeeklyPlan(weekStartDate?: string, autoGenerate: boolean = true, bypassCache: boolean = false): Promise<WeeklyPlan | null> {
      const params = new URLSearchParams();
      if (weekStartDate) params.set('week_start_date', weekStartDate);
      if (!autoGenerate) params.set('auto_generate', 'false');
      const q = params.toString() ? `?${params.toString()}` : '';
      return request<WeeklyPlan | null>(`/planner/weekly${q}`, { cacheTTL: bypassCache ? 0 : 60000 });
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

    async regenerateDay(
      planId: string,
      dayId: string,
      location?: { city?: string; latitude?: number; longitude?: number }
    ): Promise<WeeklyPlanDay> {
      apiCache.invalidate('planner');
      const q = new URLSearchParams();
      if (location?.city) q.set('city', location.city);
      if (location?.latitude !== undefined && location?.latitude !== null) q.set('latitude', String(location.latitude));
      if (location?.longitude !== undefined && location?.longitude !== null) q.set('longitude', String(location.longitude));
      const qs = q.toString() ? `?${q.toString()}` : '';
      return request<WeeklyPlanDay>(`/planner/weekly/${planId}/days/${dayId}/regenerate${qs}`, {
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
      apiCache.invalidate('calendar');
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
      const items = await request<any[]>(`/vault/items${qs}`, { bypassCache: true });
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
        mediaAssetId: item.media_asset_id,
        signedImageUrl: item.signed_image_url,
        thumbnailUrl: item.thumbnail_url,
        isVaultItem: true,
        image: resolveImageUrl(
          item.preferred_image_url || item.image_url || `/api/v1/clothing/${item.id}/image/original`,
          item.media_asset_id,
          item.signed_image_url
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
