/**
 * TailorBird Client-Side Image Optimizer Wrapper
 *
 * Delegates directly to the centralized `< 500 KB` (<= 511,999 bytes) optimizer
 * in `prepareImageForUpload.ts` so every upload path shares identical sizing,
 * orientation, transparency, and single-upload guarantees.
 */

import {
  prepareImageForUpload,
  MAX_STORED_IMAGE_BYTES,
} from './prepareImageForUpload';

export type OptimizationPreset = 'feed' | 'moment' | 'thumbnail' | 'preview';

export interface OptimizationOptions {
  preset?: OptimizationPreset;
  maxWidth?: number;
  maxHeight?: number;
  quality?: number;
  generateThumbnail?: boolean;
  thumbnailMaxWidth?: number;
  thumbnailQuality?: number;
}

export interface OptimizedImageResult {
  originalFile: File;
  optimizedFile: File;
  thumbnailFile?: File;
  previewUrl: string;
  thumbnailUrl?: string;
  uploadId: string;
  width: number;
  height: number;
  originalSize: number;
  optimizedSize: number;
  savedBytes: number;
  compressionRatio: number;
  format: 'image/webp' | 'image/jpeg' | 'image/png';
  processingTimeMs: number;
  skipped: boolean;
}

export function formatBytes(bytes: number, decimals: number = 1): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const dm = decimals < 0 ? 0 : decimals;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(dm))} ${sizes[i]}`;
}

export async function optimizeImage(
  file: File,
  options: OptimizationOptions = {}
): Promise<OptimizedImageResult> {
  const startTime = performance.now();
  const maxDim = Math.min(options.maxWidth || 2000, options.maxHeight || 2000, 2000);

  const prepared = await prepareImageForUpload(file, {
    maxDimension: maxDim,
    targetMaxBytes: MAX_STORED_IMAGE_BYTES,
  });

  const previewUrl = URL.createObjectURL(prepared.file);
  const fmt = (
    prepared.format === 'image/png' || prepared.format === 'image/jpeg'
      ? prepared.format
      : 'image/webp'
  ) as 'image/webp' | 'image/jpeg' | 'image/png';

  return {
    originalFile: file,
    optimizedFile: prepared.file,
    previewUrl,
    uploadId: prepared.uploadId,
    width: prepared.width,
    height: prepared.height,
    originalSize: prepared.originalSize,
    optimizedSize: prepared.finalSize,
    savedBytes: prepared.savedBytes,
    compressionRatio: prepared.compressionRatio,
    format: fmt,
    processingTimeMs: Math.round(performance.now() - startTime),
    skipped: !prepared.compressed,
  };
}
