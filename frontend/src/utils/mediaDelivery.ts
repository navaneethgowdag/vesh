/**
 * TailorBird Signed Media Delivery & In-Memory Expiry Cache
 *
 * - Caches short-lived Backblaze B2 signed GET URLs in memory keyed by `media_id`.
 * - Never persists signed URLs to localStorage or PostgreSQL.
 * - Renews expired URLs automatically via `/api/v1/media/{mediaId}/signed-url` or batch
 *   `/api/v1/media/signed-urls` without re-uploading images or triggering re-analysis.
 * - Deduplicates concurrent refresh requests per `media_id`.
 */

import { useState, useEffect, useCallback } from 'react';
import { getApiBaseUrl, getBackendOrigin } from './apiUrl';

interface CachedSignedEntry {
  signedUrl: string;
  expiresAtMs: number;
}

const EXPIRY_SAFETY_BUFFER_MS = 30_000; // Refresh 30s before 300s expiry
const DEFAULT_TTL_SECONDS = 300;
const UUID_MEDIA_REGEX = /\/media\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?:$|[/?#])/i;

const signedUrlCache = new Map<string, CachedSignedEntry>();
const inflightRequests = new Map<string, Promise<string | null>>();

function getStoredAuthToken(): string | null {
  try {
    return localStorage.getItem('stylesphere_token');
  } catch {
    return null;
  }
}

export function extractMediaId(url?: string | null): string | null {
  if (!url || typeof url !== 'string') return null;
  const match = url.match(UUID_MEDIA_REGEX);
  return match ? match[1] : null;
}

export function registerSignedUrl(
  mediaId?: string | null,
  signedUrl?: string | null,
  expiresAt?: string | number | null
): void {
  if (!mediaId || !signedUrl) return;
  let expiresAtMs = Date.now() + DEFAULT_TTL_SECONDS * 1000;
  if (typeof expiresAt === 'number') {
    expiresAtMs = Date.now() + expiresAt * 1000;
  } else if (typeof expiresAt === 'string') {
    const parsed = Date.parse(expiresAt);
    if (!Number.isNaN(parsed)) {
      expiresAtMs = parsed;
    }
  }
  signedUrlCache.set(String(mediaId), { signedUrl, expiresAtMs });
}

export function getCachedSignedUrl(mediaId?: string | null): string | null {
  if (!mediaId) return null;
  const entry = signedUrlCache.get(String(mediaId));
  if (!entry) return null;
  if (Date.now() >= entry.expiresAtMs - EXPIRY_SAFETY_BUFFER_MS) {
    signedUrlCache.delete(String(mediaId));
    return null;
  }
  return entry.signedUrl;
}

export function invalidateSignedUrl(mediaId?: string | null): void {
  if (!mediaId) return;
  signedUrlCache.delete(String(mediaId));
}

export function clearSignedUrlCache(): void {
  signedUrlCache.clear();
  inflightRequests.clear();
}

export async function refreshSignedUrl(mediaId: string): Promise<string | null> {
  if (!mediaId) return null;

  const existingValid = getCachedSignedUrl(mediaId);
  if (existingValid) return existingValid;

  const inflight = inflightRequests.get(mediaId);
  if (inflight) return inflight;

  const promise = (async () => {
    try {
      const apiBase = getApiBaseUrl();
      const headers: Record<string, string> = {};
      const token = getStoredAuthToken();
      if (token) headers['Authorization'] = `Bearer ${token}`;

      const res = await fetch(`${apiBase}/media/${mediaId}/signed-url`, {
        method: 'GET',
        credentials: 'include',
        headers,
      });
      if (!res.ok) return null;
      const data = await res.json();
      if (data?.signed_url) {
        registerSignedUrl(mediaId, data.signed_url, data.expires_at || data.expires_in);
        return data.signed_url as string;
      }
      return null;
    } catch {
      return null;
    } finally {
      inflightRequests.delete(mediaId);
    }
  })();

  inflightRequests.set(mediaId, promise);
  return promise;
}

export async function refreshSignedUrlsBatch(mediaIds: string[]): Promise<Record<string, string>> {
  const uniqueIds = Array.from(new Set(mediaIds.filter(Boolean)));
  if (uniqueIds.length === 0) return {};

  const missing: string[] = [];
  const result: Record<string, string> = {};
  for (const id of uniqueIds) {
    const cached = getCachedSignedUrl(id);
    if (cached) {
      result[id] = cached;
    } else {
      missing.push(id);
    }
  }

  if (missing.length === 0) return result;

  try {
    const apiBase = getApiBaseUrl();
    const headers: Record<string, string> = { 'Content-Type': 'application/json' };
    const token = getStoredAuthToken();
    if (token) headers['Authorization'] = `Bearer ${token}`;

    const res = await fetch(`${apiBase}/media/signed-urls`, {
      method: 'POST',
      credentials: 'include',
      headers,
      body: JSON.stringify({ media_ids: missing }),
    });
    if (!res.ok) return result;
    const data = await res.json();
    const urlsMap = data?.urls || {};
    for (const [id, info] of Object.entries<any>(urlsMap)) {
      if (info?.signed_url) {
        registerSignedUrl(id, info.signed_url, info.expires_at || info.expires_in);
        result[id] = info.signed_url;
      }
    }
  } catch {
    // Non-fatal fallback
  }
  return result;
}

export function resolveDeliveredMediaUrl(
  rawUrl?: string | null,
  explicitMediaId?: string | null,
  explicitSignedUrl?: string | null
): string {
  const mediaId = explicitMediaId || extractMediaId(rawUrl);

  if (explicitSignedUrl) {
    if (mediaId) registerSignedUrl(mediaId, explicitSignedUrl);
    return explicitSignedUrl;
  }

  if (mediaId) {
    const cached = getCachedSignedUrl(mediaId);
    if (cached) return cached;
  }

  if (!rawUrl || typeof rawUrl !== 'string') return '';
  const trimmed = rawUrl.trim();
  if (!trimmed) return '';

  if (
    trimmed.startsWith('http://') ||
    trimmed.startsWith('https://') ||
    trimmed.startsWith('data:') ||
    trimmed.startsWith('blob:')
  ) {
    return trimmed;
  }

  const origin = getBackendOrigin();
  const path = trimmed.startsWith('/') ? trimmed : `/${trimmed}`;
  return `${origin}${path}`;
}

/**
 * React hook resolving a media image URL with automatic signed-URL cache renewal
 * when expired or when `onImageError` detects an expired presigned signature.
 */
export function useSignedMediaUrl(
  rawUrl?: string | null,
  fallbackUrl: string = '',
  explicitMediaId?: string | null,
  explicitSignedUrl?: string | null
) {
  const mediaId = explicitMediaId || extractMediaId(rawUrl);
  const [src, setSrc] = useState<string>(
    () => resolveDeliveredMediaUrl(rawUrl, mediaId, explicitSignedUrl) || fallbackUrl
  );
  const [renewAttempted, setRenewAttempted] = useState(false);

  useEffect(() => {
    setRenewAttempted(false);
    const resolved = resolveDeliveredMediaUrl(rawUrl, mediaId, explicitSignedUrl);
    setSrc(resolved || fallbackUrl);
  }, [rawUrl, mediaId, explicitSignedUrl, fallbackUrl]);

  const handleImageError = useCallback(async () => {
    if (mediaId && !renewAttempted) {
      setRenewAttempted(true);
      invalidateSignedUrl(mediaId);
      const renewed = await refreshSignedUrl(mediaId);
      if (renewed && renewed !== src) {
        setSrc(renewed);
        return;
      }
    }
    if (fallbackUrl && src !== fallbackUrl) {
      setSrc(fallbackUrl);
    }
  }, [mediaId, renewAttempted, fallbackUrl, src]);

  return { src, handleImageError };
}
