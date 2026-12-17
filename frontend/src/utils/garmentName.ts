/**
 * Utility to ensure garment labels shown in the UI are clean human-readable names,
 * never raw camera/image filenames (e.g. IMG_20261204_193257.jpg, WhatsApp Image..., Screenshot...).
 */

export function isImageFilenameLike(raw?: string | null): boolean {
  const txt = (raw || '').trim();
  if (!txt) return true;

  if (/\.(jpg|jpeg|png|webp|gif|heic|heif|avif|bmp)\b/i.test(txt)) {
    return true;
  }

  if (
    /^(img|pxl|dsc|dcim|mvimg|vid|photo|image|screenshot|whatsapp[\s_-]*image|fb_img|snapchat|ig_)[\s_\-0-9a-z]*$/i.test(
      txt
    )
  ) {
    return true;
  }

  if (/\bwa\d{3,}\b/i.test(txt)) {
    return true;
  }

  const digits = (txt.match(/\d/g) || []).length;
  const letters = (txt.match(/[a-zA-Z]/g) || []).length;
  if (digits >= 6 && digits >= letters) {
    return true;
  }

  // Catch random product/storage IDs with no spaces (e.g. 61Zdo8EzwWL, 410Dman9HrL, 10000163847)
  if (!txt.includes(' ')) {
    if (/^\d{6,}$/.test(txt)) {
      return true;
    }
    if (txt.length >= 8 && digits >= 2 && letters >= 3 && /^[A-Za-z0-9_-]+$/.test(txt)) {
      return true;
    }
  }

  return false;
}

export function formatGarmentName(
  name?: string | null,
  category?: string | null,
  color?: string | null
): string {
  const cleanName = (name || '').trim();
  if (cleanName && !isImageFilenameLike(cleanName)) {
    return cleanName;
  }

  const cleanCat = (category || '').trim();
  const cleanColor = (color || '').trim();
  const validColor =
    cleanColor && !['unknown', 'unclassified', 'none', 'null'].includes(cleanColor.toLowerCase())
      ? cleanColor
      : '';
  const validCat =
    cleanCat && !['unknown', 'unclassified', 'none', 'null'].includes(cleanCat.toLowerCase())
      ? cleanCat
      : 'Wardrobe Piece';

  if (validColor && !validCat.toLowerCase().includes(validColor.toLowerCase())) {
    return `${validColor} ${validCat}`;
  }
  return validCat;
}
