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
      <div className="rounded-[4px] border border-dashed border-[#DDD8CC] dark:border-[#343B36] bg-[#EDE7DA]/60 dark:bg-[#1F2421] p-8 text-center">
        <Shirt className="w-7 h-7 mx-auto mb-2 text-[#656A63] dark:text-[#A3ABA5] opacity-60" />
        <p className="text-sm text-[#656A63] dark:text-[#A3ABA5]">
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
      {ordered.map((piece, idx) => {
        const displayName = formatGarmentName(piece.name, piece.category, piece.color);
        const slotTints = [
          'bg-[#EBD386]/35 dark:bg-[#2A2920]',
          'bg-[#A3B8CE]/35 dark:bg-[#20272C]',
          'bg-[#E3B29D]/35 dark:bg-[#2B2320]',
          'bg-[#DCE7E2]/55 dark:bg-[#1F2925]',
        ];
        const tileBg = slotTints[idx % slotTints.length];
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
                'relative aspect-[3/4] rounded-[4px] overflow-hidden border border-[#DDD8CC]/90 dark:border-[#343B36] transition-colors duration-200',
                tileBg,
                onPieceClick && 'cursor-pointer hover:border-[#23483E] dark:hover:border-[#79A896]'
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
              {onReplacePiece && (
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onReplacePiece(piece);
                  }}
                  title={`Swap ${displayName}`}
                  aria-label={`Swap ${displayName}`}
                  className="absolute bottom-2 right-2 min-h-[36px] min-w-[36px] px-2.5 py-1.5 rounded-[2px] bg-[#F5F1E8]/95 dark:bg-[#171A18]/95 text-[#232923] dark:text-[#F5F1E8] border border-[#DDD8CC] dark:border-[#343B36] hover:border-[#23483E] hover:text-[#23483E] dark:hover:text-[#79A896] transition-colors inline-flex items-center gap-1 text-xs font-medium cursor-pointer"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Swap</span>
                </button>
              )}
            </div>

            <div className="pt-2 flex items-center justify-between gap-2">
              <p className="text-[14px] font-sans font-medium text-[#232923] dark:text-[#F5F1E8] truncate">
                {displayName}
              </p>
            </div>
          </div>
        );
      })}
    </div>
  );
};
