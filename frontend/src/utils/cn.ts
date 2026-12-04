import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';
import neutralAvatarSvg from '../assets/avatars/neutral.svg';
import { FALLBACK_POST_IMAGE } from './imageUrl';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

// Fallback faceless illustrated fashion avatar
export const DEFAULT_AVATAR = neutralAvatarSvg;

export const FALLBACK_GARMENT_IMAGE = FALLBACK_POST_IMAGE;

export const FALLBACK_OUTFIT_IMAGE = FALLBACK_POST_IMAGE;

