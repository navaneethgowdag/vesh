/**
 * Image URL resolution utility for TailorBird.
 * Prioritizes cached/dynamic signed URLs when available,
 * and falls back cleanly to a neutral inline placeholder when no image is present.
 */

import { getBackendOrigin } from './apiUrl';
import { resolveDeliveredMediaUrl } from './mediaDelivery';
import neutralAvatarSvg from '../assets/avatars/neutral.svg';

const NEUTRAL_PLACEHOLDER_SVG =
  "data:image/svg+xml;utf8," +
  encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 500" fill="none">
      <rect width="400" height="500" fill="#FAF6F0"/>
      <path d="M200 185c-11 0-20 9-20 20 0 8 5 15 12 18v12l-74 44c-6 3.5-8 11-4 17 2 3.5 6 5.5 10 5.5h152c6.5 0 12-5.5 12-12 0-4.5-2.5-8.5-6-10.5l-74-44v-12c7-3 12-10 12-18 0-11-9-20-20-20z" stroke="#B49B82" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" opacity="0.55"/>
    </svg>`
  );

export const FALLBACK_POST_IMAGE = NEUTRAL_PLACEHOLDER_SVG;

export const FALLBACK_AVATAR_IMAGE = neutralAvatarSvg;

export { getBackendOrigin };

export function resolveImageUrl(
  url: string | null | undefined,
  mediaId?: string | null,
  signedUrl?: string | null
): string {
  return resolveDeliveredMediaUrl(url, mediaId, signedUrl);
}
