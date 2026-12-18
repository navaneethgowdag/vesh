/**
 * Standardizes outfit garment display order across all pages:
 * - Standard outfits: Innerwear/Base -> Top -> Bottom -> Outerwear -> Footwear -> Accessories
 * - One-piece / traditional full outfits (Dresses, Jumpsuits, Saree, Lehenga, Sherwani):
 *   Complete garment first -> Compatible layers/outerwear -> Footwear -> Accessories
 */

export interface OrderablePiece {
  id?: string;
  category?: string | null;
  subcategory?: string | null;
  article_type?: string | null;
  master_category?: string | null;
  slot?: string | null;
  role?: string | null;
  [key: string]: any;
}

const ONE_PIECE_KEYWORDS = [
  'dress',
  'dresses',
  'western_dress',
  'jumpsuit',
  'romper',
  'saree',
  'lehenga',
  'anarkali',
  'gown',
  'sherwani',
  'salwar_suit',
  'ethnic_set',
  'coord',
];

const INNERWEAR_KEYWORDS = ['innerwear', 'base', 'undershirt', 'camisole', 'slip', 'thermal', 'blouse'];
const TOP_KEYWORDS = ['top', 'tops', 'shirt', 't-shirt', 't_shirt', 'tshirt', 'polo', 'kurta', 'kurti', 'sweater', 'knit', 'hoodie', 'sweatshirt', 'tunic'];
const BOTTOM_KEYWORDS = ['bottom', 'bottoms', 'pant', 'pants', 'trouser', 'trousers', 'jean', 'jeans', 'skirt', 'short', 'shorts', 'churidar', 'salwar', 'palazzo', 'dhoti', 'legging'];
const OUTERWEAR_KEYWORDS = ['outerwear', 'jacket', 'blazer', 'coat', 'cardigan', 'shrug', 'dupatta', 'stole', 'vest', 'waistcoat', 'nehru'];
const FOOTWEAR_KEYWORDS = ['shoe', 'shoes', 'footwear', 'sneaker', 'sneakers', 'sandal', 'sandals', 'heel', 'heels', 'flat', 'flats', 'boot', 'boots', 'loafer', 'loafers', 'formal_shoes', 'juttis', 'mojari'];
const ACCESSORY_KEYWORDS = ['accessory', 'accessories', 'other_accessory', 'bag', 'bags', 'handbag', 'backpack', 'belt', 'watch', 'scarf', 'sunglasses', 'hat', 'cap', 'jewelry', 'jewellery', 'tie', 'pocket_square'];

function matchesAny(text: string, keywords: string[]): boolean {
  return keywords.some((kw) => text === kw || text.includes(kw));
}

export function getOutfitSlotRank(piece: OrderablePiece, hasOnePiece: boolean): number {
  const order: Record<string, number> = {set:1, western_dress:1, western_top:1, indian_kurta:1, indian_kurti:1, indian_sherwani:1, indian_saree:1, indian_blouse:2, indian_lehenga:1, western_bottom:2, indian_bottom:2, indian_dupatta:3, outerwear:3, footwear:4, accessory:5};
  const role = piece.garment_role || piece.role;
  if (role && Object.hasOwnProperty.call(order, role)) return order[role];
  const raw = [
    piece.slot,
    piece.role,
    piece.category,
    piece.subcategory,
    piece.article_type,
    piece.master_category,
  ]
    .filter(Boolean)
    .join(' ')
    .toLowerCase()
    .replace(/[-]+/g, '_');

  if (matchesAny(raw, ONE_PIECE_KEYWORDS)) return 1;
  if (matchesAny(raw, INNERWEAR_KEYWORDS)) return hasOnePiece ? 2 : 0;
  if (matchesAny(raw, TOP_KEYWORDS)) return hasOnePiece ? 2 : 1;
  if (matchesAny(raw, BOTTOM_KEYWORDS)) return 2;
  if (matchesAny(raw, OUTERWEAR_KEYWORDS)) return 3;
  if (matchesAny(raw, FOOTWEAR_KEYWORDS)) return 4;
  if (matchesAny(raw, ACCESSORY_KEYWORDS)) return 5;
  return 6;
}

export function sortOutfitPieces<T extends OrderablePiece>(pieces: T[] | null | undefined): T[] {
  if (!Array.isArray(pieces) || pieces.length <= 1) {
    return Array.isArray(pieces) ? pieces : [];
  }

  const hasOnePiece = pieces.some((p) => {
    const raw = [p.slot, p.role, p.category, p.subcategory, p.article_type]
      .filter(Boolean)
      .join(' ')
      .toLowerCase();
    return matchesAny(raw, ONE_PIECE_KEYWORDS);
  });

  return [...pieces].sort((a, b) => getOutfitSlotRank(a, hasOnePiece) - getOutfitSlotRank(b, hasOnePiece));
}
