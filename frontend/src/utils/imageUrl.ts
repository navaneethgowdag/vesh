/**
 * Image URL resolution utility for TailorBird.
 * Prioritizes cached/dynamic signed Backblaze B2 URLs when available,
 * and falls back cleanly to resolved backend media routes for historical assets.
 */

import { getBackendOrigin } from './apiUrl';
import { resolveDeliveredMediaUrl } from './mediaDelivery';

export const FALLBACK_POST_IMAGE =
  'https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=1000&q=80';

export const FALLBACK_AVATAR_IMAGE =
  'https://images.unsplash.com/photo-1534528741775-53994a69daeb?auto=format&fit=crop&w=600&q=80';

export { getBackendOrigin };

export function resolveImageUrl(
  url: string | null | undefined,
  mediaId?: string | null,
  signedUrl?: string | null
): string {
  return resolveDeliveredMediaUrl(url, mediaId, signedUrl);
}
