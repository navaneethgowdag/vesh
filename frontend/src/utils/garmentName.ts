/**
 * Centralized garment-category label utility.
 * Never exposes uploaded image filenames, IDs, storage keys, or long descriptive titles.
 * Always returns a clean, simple garment category label (e.g. Shirt, T-shirt, Pants, Shoes),
 * with a neutral "Clothing item" fallback when category is unavailable.
 */

const CATEGORY_LABEL_MAP: Record<string, string> = {
  shirt: 'Shirt',
  shirts: 'Shirt',
  top: 'Top',
  tops: 'Top',
  t_shirt: 'T-shirt',
  't-shirt': 'T-shirt',
  tshirt: 'T-shirt',
  tshirts: 'T-shirt',
  polo: 'T-shirt',
  blouse: 'Blouse',
  kurta: 'Kurta',
  kurti: 'Kurti',
  sweater: 'Sweater',
  sweaters: 'Sweater',
  pullover: 'Sweater',
  knitwear: 'Sweater',
  cardigan: 'Cardigan',
  hoodie: 'Hoodie',
  sweatshirt: 'Sweatshirt',
  jacket: 'Jacket',
  jackets: 'Jacket',
  outerwear: 'Jacket',
  blazer: 'Blazer',
  coat: 'Coat',
  vest: 'Vest',
  waistcoat: 'Waistcoat',
  pant: 'Pants',
  pants: 'Pants',
  trouser: 'Pants',
  trousers: 'Pants',
  bottom: 'Pants',
  bottoms: 'Pants',
  chino: 'Pants',
  chinos: 'Pants',
  jean: 'Jeans',
  jeans: 'Jeans',
  denim: 'Jeans',
  short: 'Shorts',
  shorts: 'Shorts',
  skirt: 'Skirt',
  skirts: 'Skirt',
  dress: 'Dress',
  dresses: 'Dress',
  western_dress: 'Dress',
  jumpsuit: 'Jumpsuit',
  romper: 'Jumpsuit',
  saree: 'Saree',
  lehenga: 'Lehenga',
  salwar: 'Salwar',
  churidar: 'Churidar',
  sherwani: 'Sherwani',
  dupatta: 'Dupatta',
  shoe: 'Shoes',
  shoes: 'Shoes',
  footwear: 'Shoes',
  formal_shoes: 'Shoes',
  loafer: 'Shoes',
  loafers: 'Shoes',
  sneaker: 'Sneakers',
  sneakers: 'Sneakers',
  sandal: 'Sandals',
  sandals: 'Sandals',
  heel: 'Heels',
  heels: 'Heels',
  flat: 'Flats',
  flats: 'Flats',
  boot: 'Boots',
  boots: 'Boots',
  bag: 'Bag',
  bags: 'Bag',
  handbag: 'Bag',
  backpack: 'Bag',
  belt: 'Belt',
  watch: 'Watch',
  scarf: 'Scarf',
  tie: 'Tie',
  accessory: 'Accessory',
  accessories: 'Accessory',
  other_accessory: 'Accessory',
};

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

export function getGarmentCategoryLabel(
  category?: string | null,
  fallbackName?: string | null
): string {
  const rawCat = (category || '').trim();
  if (rawCat && !isImageFilenameLike(rawCat)) {
    const key = rawCat.toLowerCase().replace(/\s+/g, '_');
    if (CATEGORY_LABEL_MAP[key]) {
      return CATEGORY_LABEL_MAP[key];
    }
    if (!['unknown', 'unclassified', 'none', 'null', 'other', 'piece', 'item'].includes(key)) {
      // Return clean single-category Title Case
      return rawCat
        .replace(/_/g, ' ')
        .replace(/\b\w/g, (c) => c.toUpperCase());
    }
  }

  // Fallback: check if fallbackName maps directly to a known simple category
  const rawName = (fallbackName || '').trim();
  if (rawName && !isImageFilenameLike(rawName)) {
    const nameKey = rawName.toLowerCase().replace(/\s+/g, '_');
    if (CATEGORY_LABEL_MAP[nameKey]) {
      return CATEGORY_LABEL_MAP[nameKey];
    }
  }

  return 'Clothing item';
}

export function formatGarmentName(
  name?: string | null,
  category?: string | null,
  _color?: string | null
): string {
  return getGarmentCategoryLabel(category, name);
}
