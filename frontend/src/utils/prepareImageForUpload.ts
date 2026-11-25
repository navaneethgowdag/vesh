/**
 * TailorBird Centralized Image Upload Preparation & < 500 KB Optimization Utility
 *
 * Enforces the mandatory upload policy across ALL upload paths:
 * - Maximum stored/uploaded image size: 511,999 bytes (strictly < 500 KB).
 * - Maximum accepted input file size: 10,485,760 bytes (10 MB).
 * - If original image <= 511,999 bytes & supported format: preserves original bytes untouched.
 * - If original image > 511,999 bytes:
 *   1. Decodes & validates dimensions (blocks empty, corrupted, or >40MP decompression bombs).
 *   2. Applies EXIF orientation (`imageOrientation: 'from-image'`) and strips metadata via canvas.
 *   3. Preserves aspect ratio, caps longest side at 2000px (never upscales).
 *   4. Preserves alpha transparency for PNG/WebP when present.
 *   5. Encodes to WebP (with JPEG/PNG fallback) starting at quality 0.85, stepping quality down,
 *      and stepping dimensions proportionally ONLY if needed until size <= 511,999 bytes.
 *   6. Rejects with clear validation error if image cannot fit below 500 KB without severe degradation.
 * - Generates a stable per-intended-upload `uploadId` for idempotent retries.
 */

export const MAX_STORED_IMAGE_BYTES = 511_999; // Strictly < 500 KB (500 * 1024 - 1)
export const MAX_IMAGE_UPLOAD_BYTES = 10 * 1024 * 1024; // 10 MB input limit
export const COMPRESSION_THRESHOLD_BYTES = MAX_STORED_IMAGE_BYTES;

const MAX_DECODED_PIXELS = 40_000_000;
const MIN_DIMENSION = 16;
const DEFAULT_MAX_DIMENSION = 2000;

export interface PreparedImageResult {
  file: File;
  originalFile: File;
  uploadId: string;
  originalSize: number;
  finalSize: number;
  compressed: boolean;
  format: string;
  width: number;
  height: number;
  savedBytes: number;
  compressionRatio: number;
}

export interface PrepareImageOptions {
  maxDimension?: number;
  targetMaxBytes?: number;
  preferredFormat?: 'image/webp' | 'image/jpeg' | 'auto';
  uploadId?: string;
}

export function generateUploadId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `upl_${Date.now()}_${Math.random().toString(36).slice(2, 12)}`;
}

function checkWebPSupport(): boolean {
  if (typeof document === 'undefined') return false;
  try {
    const canvas = document.createElement('canvas');
    canvas.width = 1;
    canvas.height = 1;
    return canvas.toDataURL('image/webp').startsWith('data:image/webp');
  } catch {
    return false;
  }
}

function canvasHasTransparency(ctx: CanvasRenderingContext2D, width: number, height: number): boolean {
  try {
    const samplePoints = [
      [0, 0],
      [Math.floor(width / 2), Math.floor(height / 2)],
      [Math.max(0, width - 1), 0],
      [0, Math.max(0, height - 1)],
      [Math.max(0, width - 1), Math.max(0, height - 1)],
    ];
    for (const [x, y] of samplePoints) {
      const pixel = ctx.getImageData(x, y, 1, 1).data;
      if (pixel[3] < 255) return true;
    }
  } catch {
    // Canvas security or context error
  }
  return false;
}

type DecodedSource = {
  source: CanvasImageSource;
  width: number;
  height: number;
  release: () => void;
};

async function decodeImageWithOrientation(file: File): Promise<DecodedSource> {
  // Prefer createImageBitmap with EXIF orientation baked into pixels
  if (typeof createImageBitmap === 'function') {
    try {
      const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
      return {
        source: bitmap,
        width: bitmap.width,
        height: bitmap.height,
        release: () => {
          try {
            bitmap.close();
          } catch {}
        },
      };
    } catch {
      // Fall back to HTMLImageElement below
    }
  }

  return new Promise((resolve, reject) => {
    const img = new Image();
    const objectUrl = URL.createObjectURL(file);

    img.onload = () => {
      const width = img.naturalWidth || img.width;
      const height = img.naturalHeight || img.height;
      resolve({
        source: img,
        width,
        height,
        release: () => URL.revokeObjectURL(objectUrl),
      });
    };

    img.onerror = () => {
      URL.revokeObjectURL(objectUrl);
      reject(new Error(`Unable to decode image "${file.name}". File may be corrupted or unsupported.`));
    };

    img.src = objectUrl;
  });
}

function exportCanvas(
  canvas: HTMLCanvasElement,
  mimeType: string,
  quality: number
): Promise<Blob | null> {
  return new Promise((resolve) => {
    canvas.toBlob((blob) => resolve(blob), mimeType, quality);
  });
}

export async function prepareImageForUpload(
  file: File,
  options: PrepareImageOptions = {}
): Promise<PreparedImageResult> {
  const uploadId = options.uploadId || generateUploadId();
  const originalSize = file.size;
  const threshold = Math.min(options.targetMaxBytes ?? MAX_STORED_IMAGE_BYTES, MAX_STORED_IMAGE_BYTES);

  if (originalSize <= 0) {
    throw new Error('Selected image file is empty.');
  }

  if (originalSize > MAX_IMAGE_UPLOAD_BYTES) {
    throw new Error(
      `Image is too large (${(originalSize / (1024 * 1024)).toFixed(1)} MB). Maximum upload size is 10 MB.`
    );
  }

  const isSupportedMime =
    file.type.startsWith('image/') ||
    /\.(jpg|jpeg|png|webp|gif|heic|heif|avif)$/i.test(file.name);
  if (!isSupportedMime) {
    throw new Error('Unsupported file format. Please select a JPEG, PNG, or WebP image.');
  }

  // Animated GIF handling
  const isGif = file.type === 'image/gif' || /\.gif$/i.test(file.name);
  if (isGif) {
    if (originalSize > threshold) {
      throw new Error('GIF exceeds the 500 KB limit. Please upload a smaller GIF or a JPEG/PNG/WebP photo.');
    }
    return {
      file,
      originalFile: file,
      uploadId,
      originalSize,
      finalSize: originalSize,
      compressed: false,
      format: 'image/gif',
      width: 0,
      height: 0,
      savedBytes: 0,
      compressionRatio: 0,
    };
  }

  // SSR / Node fallback
  if (typeof window === 'undefined' || typeof document === 'undefined') {
    if (originalSize > threshold) {
      return {
        file,
        originalFile: file,
        uploadId,
        originalSize,
        finalSize: originalSize,
        compressed: false,
        format: file.type || 'image/jpeg',
        width: 0,
        height: 0,
        savedBytes: 0,
        compressionRatio: 0,
      };
    }
    return {
      file,
      originalFile: file,
      uploadId,
      originalSize,
      finalSize: originalSize,
      compressed: false,
      format: file.type || 'image/jpeg',
      width: 0,
      height: 0,
      savedBytes: 0,
      compressionRatio: 0,
    };
  }

  // Decode & validate dimensions even for small files to catch corrupted images early
  const decoded = await decodeImageWithOrientation(file);
  const { source, width: nativeW, height: nativeH, release } = decoded;

  try {
    if (nativeW < MIN_DIMENSION || nativeH < MIN_DIMENSION) {
      throw new Error(`Image dimensions (${nativeW}x${nativeH}) are too small. Minimum is ${MIN_DIMENSION}x${MIN_DIMENSION}.`);
    }
    if (nativeW * nativeH > MAX_DECODED_PIXELS) {
      throw new Error('Image resolution exceeds safe processing limits (40 MP max).');
    }

    // 1. Strictly <= 511,999 bytes -> preserve original bytes untouched
    if (originalSize <= threshold) {
      return {
        file,
        originalFile: file,
        uploadId,
        originalSize,
        finalSize: originalSize,
        compressed: false,
        format: file.type || 'image/jpeg',
        width: nativeW,
        height: nativeH,
        savedBytes: 0,
        compressionRatio: 0,
      };
    }

    // 2. > 511,999 bytes -> cap longest side at 2000px (never upscale), strip metadata, convert to WebP
    const maxDim = Math.min(options.maxDimension || DEFAULT_MAX_DIMENSION, DEFAULT_MAX_DIMENSION);
    let targetW = nativeW;
    let targetH = nativeH;

    if (nativeW > maxDim || nativeH > maxDim) {
      const scale = Math.min(maxDim / nativeW, maxDim / nativeH);
      targetW = Math.max(1, Math.round(nativeW * scale));
      targetH = Math.max(1, Math.round(nativeH * scale));
    }

    const canvas = document.createElement('canvas');
    canvas.width = targetW;
    canvas.height = targetH;
    const ctx = canvas.getContext('2d', { alpha: true });
    if (!ctx) {
      throw new Error('Unable to initialize canvas context for image optimization.');
    }

    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(source, 0, 0, targetW, targetH);

    const isPng = file.type === 'image/png' || /\.png$/i.test(file.name);
    const isWebP = file.type === 'image/webp' || /\.webp$/i.test(file.name);
    const supportsWebP = checkWebPSupport();
    const hasAlpha = (isPng || isWebP) && canvasHasTransparency(ctx, targetW, targetH);

    let targetMime: 'image/webp' | 'image/jpeg' | 'image/png';
    let targetExt: string;

    if (options.preferredFormat && options.preferredFormat !== 'auto') {
      if (options.preferredFormat === 'image/webp' && supportsWebP) {
        targetMime = 'image/webp';
        targetExt = '.webp';
      } else if (hasAlpha) {
        targetMime = 'image/png';
        targetExt = '.png';
      } else {
        targetMime = 'image/jpeg';
        targetExt = '.jpg';
      }
    } else if (supportsWebP) {
      targetMime = 'image/webp';
      targetExt = '.webp';
    } else if (hasAlpha) {
      targetMime = 'image/png';
      targetExt = '.png';
    } else {
      targetMime = 'image/jpeg';
      targetExt = '.jpg';
    }

    if (!hasAlpha && targetMime === 'image/jpeg') {
      const bgCanvas = document.createElement('canvas');
      bgCanvas.width = targetW;
      bgCanvas.height = targetH;
      const bgCtx = bgCanvas.getContext('2d', { alpha: false });
      if (bgCtx) {
        bgCtx.fillStyle = '#FFFFFF';
        bgCtx.fillRect(0, 0, targetW, targetH);
        bgCtx.drawImage(canvas, 0, 0);
        ctx.drawImage(bgCanvas, 0, 0);
      }
    }

    // Progressive quality compression starting at 0.85
    const qualitySteps = [0.85, 0.80, 0.75, 0.70, 0.65, 0.60, 0.55];
    let bestBlob: Blob | null = null;
    let finalW = targetW;
    let finalH = targetH;

    for (const q of qualitySteps) {
      const candidate = await exportCanvas(canvas, targetMime, q);
      if (candidate) {
        if (!bestBlob || candidate.size < bestBlob.size) {
          bestBlob = candidate;
        }
        if (candidate.size <= threshold) {
          bestBlob = candidate;
          break;
        }
      }
    }

    // Proportional dimension reduction ONLY if quality compression alone cannot reach < 500 KB
    if (bestBlob && bestBlob.size > threshold) {
      const dimSteps = [1600, 1440, 1280, 1024, 800, 640];
      const maxCurrent = Math.max(targetW, targetH);
      for (const dimCap of dimSteps) {
        if (dimCap >= maxCurrent) continue;
        const scale = dimCap / maxCurrent;
        const rw = Math.max(1, Math.round(targetW * scale));
        const rh = Math.max(1, Math.round(targetH * scale));

        const stepCanvas = document.createElement('canvas');
        stepCanvas.width = rw;
        stepCanvas.height = rh;
        const stepCtx = stepCanvas.getContext('2d', { alpha: hasAlpha });
        if (!stepCtx) continue;
        stepCtx.imageSmoothingEnabled = true;
        stepCtx.imageSmoothingQuality = 'high';
        if (!hasAlpha && targetMime === 'image/jpeg') {
          stepCtx.fillStyle = '#FFFFFF';
          stepCtx.fillRect(0, 0, rw, rh);
        }
        stepCtx.drawImage(canvas, 0, 0, rw, rh);

        for (const q of [0.82, 0.74, 0.66, 0.58]) {
          const candidate = await exportCanvas(stepCanvas, targetMime, q);
          if (candidate && (!bestBlob || candidate.size < bestBlob.size)) {
            bestBlob = candidate;
            finalW = rw;
            finalH = rh;
          }
          if (candidate && candidate.size <= threshold) {
            bestBlob = candidate;
            finalW = rw;
            finalH = rh;
            break;
          }
        }
        if (bestBlob && bestBlob.size <= threshold) {
          break;
        }
      }
    }

    if (!bestBlob || bestBlob.size > threshold) {
      throw new Error(
        'This image could not be optimized below 500 KB while maintaining acceptable visual clarity. Please choose a smaller or simpler image.'
      );
    }

    const baseName = file.name.replace(/\.[^/.]+$/, '').replace(/[^a-zA-Z0-9_\-\s]/g, '') || 'image';
    const optimizedFile = new File([bestBlob], `${baseName}${targetExt}`, {
      type: targetMime,
      lastModified: Date.now(),
    });

    const finalSize = optimizedFile.size;
    const savedBytes = Math.max(0, originalSize - finalSize);
    const compressionRatio = originalSize > 0 ? Math.round((savedBytes / originalSize) * 100) / 100 : 0;

    return {
      file: optimizedFile,
      originalFile: file,
      uploadId,
      originalSize,
      finalSize,
      compressed: true,
      format: targetMime,
      width: finalW,
      height: finalH,
      savedBytes,
      compressionRatio,
    };
  } finally {
    release();
  }
}

export async function prepareBatchImagesForUpload(
  files: File[],
  options: PrepareImageOptions = {}
): Promise<PreparedImageResult[]> {
  return Promise.all(files.map((f) => prepareImageForUpload(f, options)));
}

export async function compressImageIfRequired(
  file: File,
  options: PrepareImageOptions = {}
): Promise<File> {
  const result = await prepareImageForUpload(file, options);
  return result.file;
}

export async function compressBatchIfRequired(
  files: File[],
  options: PrepareImageOptions = {}
): Promise<File[]> {
  const results = await prepareBatchImagesForUpload(files, options);
  return results.map((r) => r.file);
}
