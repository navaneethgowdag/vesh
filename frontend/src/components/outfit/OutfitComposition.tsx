import React from 'react';
import { RefreshCw, Shirt } from 'lucide-react';
import { sortOutfitPieces, OrderablePiece } from '../../utils/outfitOrder';
import { formatGarmentName } from '../../utils/garmentName';
import { resolveImageUrl, FALLBACK_POST_IMAGE } from '../../utils/imageUrl';
import { cn } from '../../utils/cn';

export interface OutfitPieceItem extends OrderablePiece {
  id: string;
  name?: string | null;
  category?: string | null;
  color?: string | null;
  brand?: string | null;
  image?: string | null;
  image_url?: string | null;
  preferredImageUrl?: string | null;
  preferred_image_url?: string | null;
}

interface OutfitCompositionProps {
  pieces: OutfitPieceItem[];
  onPieceClick?: (piece: OutfitPieceItem) => void;
  onReplacePiece?: (piece: OutfitPieceItem) => void;
  compact?: boolean;
  className?: string;
}

export const OutfitComposition: React.FC<OutfitCompositionProps> = ({
  pieces,
  onPieceClick,
  onReplacePiece,
  compact = false,
  className,
}) => {
  const ordered = React.useMemo(() => sortOutfitPieces(pieces), [pieces]);

  if (ordered.length === 0) {
    return (
      <div className="rounded-[4px] border border-dashed border-[#DFE2DB] dark:border-[#302E29] bg-[#F0F1EC]/60 dark:bg-[#201E1B] p-8 text-center">
        <Shirt className="w-7 h-7 mx-auto mb-2 text-[#747970] dark:text-[#A3A098] opacity-60" />
        <p className="text-sm text-[#747970] dark:text-[#A3A098]">
          Some garments in this outfit are no longer in your wardrobe.
        </p>
      </div>
    );
  }

  return (
    <div
      className={cn(
        compact
          ? 'grid grid-cols-2 sm:grid-cols-3 gap-3'
          : 'grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4 sm:gap-5',
        className
      )}
    >
      {ordered.map((piece) => {
        const displayName = formatGarmentName(piece.name, piece.category, piece.color);
        const imgUrl =
          resolveImageUrl(
            piece.preferredImageUrl ||
              piece.preferred_image_url ||
              piece.image ||
              piece.image_url
          ) || FALLBACK_POST_IMAGE;

        return (
          <div
            key={piece.id}
            className="group relative flex flex-col"
          >
            <div
              role={onPieceClick ? 'button' : undefined}
              tabIndex={onPieceClick ? 0 : undefined}
              onClick={() => onPieceClick?.(piece)}
              onKeyDown={(e) => {
                if (onPieceClick && (e.key === 'Enter' || e.key === ' ')) {
                  e.preventDefault();
                  onPieceClick(piece);
                }
              }}
              className={cn(
                'relative aspect-[3/4] rounded-[4px] overflow-hidden bg-[#EAECE7] dark:bg-[#24221F] border border-[#DFE2DB]/80 dark:border-[#302E29] transition-colors duration-200',
                onPieceClick && 'cursor-pointer hover:border-[#52664A] dark:hover:border-[#78916C]'
              )}
            >
              <img
                src={imgUrl}
                alt={displayName}
                loading="lazy"
                decoding="async"
                onError={(e) => {
                  if (e.currentTarget.src !== FALLBACK_POST_IMAGE) {
                    e.currentTarget.src = FALLBACK_POST_IMAGE;
                  }
                }}
                className="w-full h-full object-cover transition-transform duration-300 ease-out group-hover:scale-[1.03]"
              />
              {piece.category && (
                <span className="absolute top-2 left-2 px-2 py-0.5 rounded-[2px] bg-[#FAFAF7]/92 dark:bg-[#171614]/90 text-[#20231F] dark:text-[#F2EFE9] text-[11px] font-medium">
                  {piece.category}
                </span>
              )}
              {onReplacePiece && (
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onReplacePiece(piece);
                  }}
                  title={`Swap ${displayName}`}
                  aria-label={`Swap ${displayName}`}
                  className="absolute bottom-2 right-2 min-h-[36px] min-w-[36px] px-2.5 py-1.5 rounded-[2px] bg-[#FAFAF7]/95 dark:bg-[#171614]/95 text-[#20231F] dark:text-[#F2EFE9] border border-[#DFE2DB] dark:border-[#302E29] hover:border-[#52664A] hover:text-[#52664A] dark:hover:text-[#78916C] transition-colors inline-flex items-center gap-1 text-xs font-medium cursor-pointer"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Swap</span>
                </button>
              )}
            </div>

            <div className="pt-2.5 flex items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="text-sm font-medium text-[#20231F] dark:text-[#F2EFE9] truncate">
                  {displayName}
                </p>
                {(piece.color || piece.brand) && (
                  <p className="text-xs text-[#747970] dark:text-[#A3A098] truncate mt-0.5">
                    {[piece.color, piece.brand].filter(Boolean).join(' · ')}
                  </p>
                )}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
};
