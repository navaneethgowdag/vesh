import React from 'react';
import {
  Sparkles,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  Check,
  Trash2,
  Tag,
  ArrowRight,
} from 'lucide-react';
import { ClothingItem } from '../../types';
import { Button } from '../ui/Button';
import { FALLBACK_POST_IMAGE } from '../../utils/imageUrl';
import { useSignedMediaUrl } from '../../utils/mediaDelivery';
import { getOccasionDisplayName } from '../../constants/occasions';
import { api } from '../../services/api';
import { useApp } from '../../context/AppContext';
import { useAsyncLock } from '../../hooks/useAsyncLock';
import { formatGarmentName } from '../../utils/garmentName';

interface PendingReviewCardProps {
  item: ClothingItem;
  onReview: (item: ClothingItem) => void;
  onAccepted?: (item: ClothingItem) => void;
  selectionMode?: boolean;
  isSelected?: boolean;
  onToggleSelect?: (id: string) => void;
}

export const PendingReviewCard: React.FC<PendingReviewCardProps> = ({
  item,
  onReview,
  onAccepted,
  selectionMode = false,
  isSelected = false,
  onToggleSelect,
}) => {
  const { deleteClothingItem, refreshData, showToast } = useApp();
  const { execute: runAction, isLocked } = useAsyncLock();

  const isFailed = item.processingStatus === 'failed' || item.processingStage === 'failed';
  const isManualReview =
    item.processingStatus === 'manual_review_required' ||
    item.processingStage === 'manual_review_required';
  const isReady =
    item.processingStatus === 'ready_for_review' ||
    item.processingStatus === 'predictions_ready' ||
    item.processingStatus === 'completed' ||
    Boolean(item.reviewRequired) ||
    isManualReview;
  const isProcessing =
    !isReady &&
    !isFailed &&
    (item.processingStatus === 'queued' ||
      item.processingStatus === 'processing' ||
      item.processingStage === 'queued' ||
      item.processingStage === 'analyzing_clothing' ||
      item.processingStage === 'claimed_by_worker');

  const { src: imgUrl, handleImageError } = useSignedMediaUrl(
    item.originalImageUrl || item.preferredImageUrl || item.image,
    FALLBACK_POST_IMAGE,
    item.mediaAssetId,
    item.signedImageUrl
  );

  // Quick direct acceptance using current/predicted attributes
  const handleQuickAccept = (e: React.MouseEvent) => {
    e.stopPropagation();
    runAction(async () => {
      try {
        await api.clothing.finalize(item.id);
        showToast(`"${item.name}" accepted into your wardrobe!`, 'success');
        if (onAccepted) onAccepted(item);
        await refreshData();
      } catch (err: any) {
        showToast(err.message || 'Failed to accept item.', 'info');
      }
    });
  };

  // Re-run AI analysis if stalled or failed
  const handleRetry = (e: React.MouseEvent) => {
    e.stopPropagation();
    runAction(async () => {
      try {
        await api.clothing.reanalyze(item.id);
        showToast('Re-analyzed garment. Updating attributes...', 'success');
        await refreshData(true);
      } catch (err: any) {
        showToast(err.message || 'Retry failed.', 'info');
      }
    });
  };

  // Remove pending upload
  const handleDelete = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (confirm(`Remove "${item.name}" from pending uploads?`)) {
      runAction(async () => {
        await deleteClothingItem(item.id);
        showToast('Pending garment removed.', 'info');
      });
    }
  };

  return (
    <div
      onClick={() => {
        if (selectionMode && onToggleSelect) {
          onToggleSelect(item.id);
        } else if (isReady) {
          onReview(item);
        }
      }}
      className={`group relative bg-white dark:bg-[#1F2421] rounded-[3px] border overflow-hidden transition-all duration-300 flex flex-col ${
        selectionMode && isSelected
          ? 'border-[#23483E] ring-2 ring-[#23483E] dark:border-[#79A896] dark:ring-[#79A896] cursor-pointer'
          : isReady
            ? 'border-[#DDD8CC] dark:border-[#343B36] hover:border-[#23483E] dark:hover:border-[#79A896] cursor-pointer shadow-xs'
            : selectionMode
              ? 'border-[#DDD8CC] dark:border-[#343B36] cursor-pointer'
              : 'border-[#DDD8CC]/60 dark:border-[#343B36]/60 opacity-90'
      }`}
    >
      {/* Garment Image */}
      <div className="relative aspect-[3/4] bg-[#EFEAE0] dark:bg-[#262C28] overflow-hidden">
        {selectionMode && (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onToggleSelect?.(item.id);
            }}
            aria-label={isSelected ? `Deselect ${item.name}` : `Select ${item.name}`}
            className={`absolute top-2.5 right-2.5 z-20 w-6 h-6 rounded-[3px] border flex items-center justify-center transition-colors shadow-sm cursor-pointer ${
              isSelected
                ? 'bg-[#23483E] border-[#23483E] text-white'
                : 'bg-white/90 dark:bg-[#1F2421]/90 border-[#232923]/30 text-transparent hover:border-[#23483E]'
            }`}
          >
            <Check className="w-3.5 h-3.5" />
          </button>
        )}
        <img
          src={imgUrl}
          alt={formatGarmentName(item.name, item.category)}
          onError={handleImageError}
          className="w-full h-full object-cover transition-transform duration-300 ease-out group-hover:scale-[1.03]"
          loading="lazy"
          decoding="async"
        />

        {/* Status Pills */}
        <div className="absolute top-2.5 left-2.5 flex flex-col gap-1">
          {isProcessing && (
            <span className="bg-[#232923]/95 backdrop-blur-md text-[#F5F1E8] text-[9px] uppercase tracking-[0.14em] font-medium px-2 py-1 rounded-[2px] flex items-center gap-1.5 shadow-xs border border-white/10">
              <span className="w-1.5 h-1.5 rounded-full bg-[#79A896] animate-ping" />
              AI Analyzing...
            </span>
          )}

          {isFailed && (
            <span className="bg-rose-700/95 backdrop-blur-md text-white text-[9px] uppercase tracking-[0.14em] font-medium px-2 py-1 rounded-[2px] flex items-center gap-1 shadow-xs">
              <AlertCircle className="w-3 h-3" />
              Analysis Failed
            </span>
          )}

          {isManualReview && (
            <span className="bg-[#EBD386] text-[#232923] text-[10px] font-semibold px-2 py-0.5 rounded-[2px] flex items-center gap-1">
              <AlertCircle className="w-3 h-3" />
              Manual review
            </span>
          )}

          {isReady && !isManualReview && (
            <span className="bg-[#232923]/90 backdrop-blur-md text-[#79A896] text-[9px] uppercase tracking-[0.14em] font-medium px-2 py-1 rounded-[2px] flex items-center gap-1.5 shadow-xs border border-[#79A896]/30">
              <Sparkles className="w-3 h-3 text-[#79A896]" />
              Review Needed
            </span>
          )}
        </div>

        {/* Quick Delete Overlay Button */}
        <button
          onClick={handleDelete}
          disabled={isLocked}
          className="absolute top-2.5 right-2.5 w-7 h-7 rounded-[2px] bg-black/60 backdrop-blur-md text-white hover:bg-[#23483E] transition-colors flex items-center justify-center opacity-0 group-hover:opacity-100 cursor-pointer"
          title="Delete pending garment"
        >
          <Trash2 className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* Card Content & Predictions */}
      <div className="p-4 flex flex-col flex-1 justify-between gap-3">
        <div>
          <div className="flex items-center justify-between gap-1 mb-1">
            <span className="text-[9px] font-medium uppercase tracking-[0.16em] text-[#23483E] dark:text-[#79A896] bg-[#EFEAE0] dark:bg-[#262C28] border border-[#DDD8CC] dark:border-[#343B36] px-2 py-0.5 rounded-[2px]">
              {item.category || 'Apparel'}
            </span>
            {item.color && (
              <span className="text-[11px] text-[#656A63] dark:text-[#79A896] flex items-center gap-1.5 font-sans">
                <span
                  className="w-2.5 h-2.5 rounded-[2px] border border-black/20"
                  style={{ backgroundColor: item.color.toLowerCase() }}
                />
                {item.color}
              </span>
            )}
          </div>

          <h3 className="text-[14px] font-sans font-semibold text-[#232923] dark:text-[#F5F1E8] truncate group-hover:text-[#23483E] dark:group-hover:text-[#79A896] transition-colors">
            {formatGarmentName(item.name, item.category)}
          </h3>

          {/* Predicted Attribute & Canonical Occasion Badges */}
          <div className="flex flex-wrap items-center gap-1.5 mt-2">
            {item.pattern && (
              <span className="text-[11px] px-2 py-0.5 rounded-[2px] bg-[#EFEAE0] dark:bg-[#262C28] border border-[#DDD8CC] dark:border-[#343B36] text-[#232923] dark:text-[#F5F1E8] font-sans font-medium">
                {item.pattern}
              </span>
            )}
            {item.season && (
              <span className="text-[11px] px-2 py-0.5 rounded-[2px] bg-[#EFEAE0] dark:bg-[#262C28] border border-[#DDD8CC] dark:border-[#343B36] text-[#59554E] dark:text-[#C8BFB3] font-sans">
                {item.season}
              </span>
            )}
            {(item.suitableOccasions && item.suitableOccasions.length > 0) ? (
              <>
                {item.suitableOccasions.slice(0, 2).map((occ) => (
                  <span
                    key={occ}
                    className="text-[11px] px-2 py-0.5 rounded-[2px] bg-[#23483E]/10 border border-[#23483E]/25 text-[#23483E] dark:text-[#79A896] font-sans font-medium"
                  >
                    {getOccasionDisplayName(occ)}
                  </span>
                ))}
                {item.suitableOccasions.length > 2 && (
                  <span className="text-[11px] px-1.5 py-0.5 text-[#59554E] dark:text-[#C8BFB3] font-sans">
                    +{item.suitableOccasions.length - 2}
                  </span>
                )}
              </>
            ) : item.suitabilityStatus === 'unknown' ? (
              <span className="text-[11px] px-2 py-0.5 rounded-[2px] bg-[#EFEAE0] dark:bg-[#2C2723] text-[#59554E] dark:text-[#C8BFB3] font-sans">
                Occasion Unclassified
              </span>
            ) : (
              item.style && String(item.style) !== 'Unclassified' && (
                <span className="text-[11px] px-2 py-0.5 rounded-[2px] bg-[#EFEAE0] dark:bg-[#262C28] border border-[#DDD8CC] dark:border-[#343B36] text-[#59554E] dark:text-[#C8BFB3] font-sans">
                  {getOccasionDisplayName(String(item.style))}
                </span>
              )
            )}
          </div>
        </div>

        {/* Action Controls */}
        <div className="pt-2 border-t border-[#DDD8CC] dark:border-[#343B36] flex items-center gap-2">
          {isReady && (
            <>
              <Button
                variant="primary"
                size="sm"
                onClick={() => onReview(item)}
                icon={<ArrowRight className="w-3.5 h-3.5" />}
                className="w-full text-xs h-8 rounded-[2px] uppercase tracking-[0.1em]"
              >
                Review Piece
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={handleQuickAccept}
                disabled={isLocked}
                title="Quick Accept with AI predictions"
                icon={<Check className="w-3.5 h-3.5 text-emerald-600" />}
                className="px-2.5 h-8 flex-shrink-0 rounded-[2px] border-[#DDD8CC]"
              />
            </>
          )}

          {isFailed && (
            <Button
              variant="outline"
              size="sm"
              onClick={handleRetry}
              disabled={isLocked}
              icon={<RefreshCw className="w-3.5 h-3.5" />}
              className="w-full text-xs h-8 rounded-[2px] uppercase tracking-[0.1em] border-[#DDD8CC]"
            >
              Retry AI Analysis
            </Button>
          )}

          {isProcessing && (
            <div className="w-full text-center py-1.5 text-xs text-[#656A63] dark:text-[#79A896] flex items-center justify-center gap-1.5 font-sans">
              <RefreshCw className="w-3.5 h-3.5 animate-spin text-[#23483E]" />
              <span>Analyzing...</span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
